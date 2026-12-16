import os,re,sys,json
from pathlib import Path
from datetime import datetime
import numpy as np,pandas as pd,joblib,nltk
from tqdm import tqdm
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from sklearn.preprocessing import LabelEncoder,label_binarize
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.naive_bayes import GaussianNB
from sklearn.metrics import accuracy_score,precision_score,recall_score,f1_score,confusion_matrix,classification_report,roc_auc_score,roc_curve
from imblearn.over_sampling import SMOTE,RandomOverSampler
import torch,torch.nn as nn,torch.nn.functional as F

HERE=Path(__file__).resolve().parent; BASE=HERE.parent; ORIG=BASE/"ml_original"
sys.path.insert(0,str(ORIG))
from CRLC import ContextualRuleLearningClassifier
MD=ORIG/"model"; RD=ORIG/"results"; MD.mkdir(exist_ok=True); RD.mkdir(exist_ok=True)
TARGET="quality"
NAMES={"DT":"Decision Tree","KNN":"K-Nearest Neighbors","GNB":"Gaussian Naive Bayes","CRLC":"Contextual Rule Learning Classifier"}
META={
"high":dict(grade_code="GRADE A - APPROVED",display_quality="High Quality - Regulatory Approved",destination="Primary Supply Chain Distribution & Processing Bay",facility_unit="Bulk Processing Unit-1",action="Product meets the expected quality profile. Continue with routine quality checks.",compliance_status="Fully Compliant"),
"medium":dict(grade_code="GRADE B - CONDITIONAL",display_quality="Medium Quality - Conditional Clearance",destination="Secondary Quality Assurance & Laboratory Screening Bay",facility_unit="Holding Tank Alpha-3",action="Hold for secondary laboratory screening and supervisory review before release.",compliance_status="Conditional Hold"),
"low":dict(grade_code="GRADE C - NON-COMPLIANT",display_quality="Low Quality - Non-Compliant / Contamination Risk",destination="Biosecurity Containment & Regulatory Quarantine Bay",facility_unit="Quarantine Depot-9",action="Do not release. Isolate the batch and initiate the appropriate quality and safety investigation.",compliance_status="Rejected / Non-Compliant"),
"unrelated":dict(grade_code="INVALID / NON-FOOD RECORD",display_quality="Non-Food Input - Unrelated Description",destination="Input Rejection & Validation Filter",facility_unit="Data Input Security Firewall",action="Input rejected. Enter a food ingredient, dairy product, or food-processing description.",compliance_status="Rejected / Non-Food")}
FOOD=re.compile(r"\b(milk|dairy|cream|butter|cheese|curd|whey|lactic|yogurt|pasteur|skim|homogen|butterfat|viscosity|acidity|sensory|aroma|taste|flavor|smell|odor|spoil|putrid|rancid|sour|curdled|decay|ferment|bacterial|microbial|ingredient|food|formulation|sample|shipment|batch|beverage)\b",re.I)
NONFOOD=re.compile(r"\b(python|java|javascript|html|css|sql|script|code|algorithm|software|hardware|database|git|car|engine|vehicle|motor|president|minister|politics|election|weather|forecast|movie|film|actor|song|music|football|cricket|tennis|calculate|derivative|integral|equation|hello|hi|hey)\b",re.I)
def relevant(t):
    return bool(FOOD.search(t)) or (not NONFOOD.search(t) and len(t.split())>=3)
from functools import lru_cache
@lru_cache(maxsize=1)
def _lemmatizer():
    from nltk.stem import WordNetLemmatizer
    lm = WordNetLemmatizer()
    try:
        lm.lemmatize("milk")
    except LookupError:
        return None
    return lm

def clean(t):
    tokens = re.findall(r"[a-zA-Z0-9]+", str(t).lower())
    lm = _lemmatizer()
    return " ".join(lm.lemmatize(x) if lm else x for x in tokens if x not in ENGLISH_STOP_WORDS)
_tok=_model=_proj=None
def span_features(texts,batch_size=64):
    global _tok,_model,_proj
    if _tok is None:
        from transformers import AutoTokenizer, AutoModel
        local=os.environ.get("SPANBERT_MODEL_PATH")
        src=local if local and Path(local).exists() else "bert-base-uncased"
        _tok=AutoTokenizer.from_pretrained(src,local_files_only=bool(local))
        _model=AutoModel.from_pretrained(src,local_files_only=bool(local))
        dev=torch.device("cuda" if torch.cuda.is_available() else "cpu"); _model.eval().to(dev)
        _proj=nn.Linear(3*_model.config.hidden_size,256).to(dev)
        pp=MD/"spanbert_proj.pt"
        if pp.exists(): _proj.load_state_dict(torch.load(pp,map_location=dev))
        else:
            torch.manual_seed(42); nn.init.orthogonal_(_proj.weight); torch.save(_proj.state_dict(),pp)
        _proj.eval()
    dev=next(_model.parameters()).device; out=[]
    for i in tqdm(range(0,len(texts),batch_size),desc="SpanBERT feature extraction"):
        enc=_tok([str(x) for x in texts[i:i+batch_size]],padding=True,truncation=True,max_length=64,return_tensors="pt").to(dev)
        with torch.no_grad():
            h=_model(**enc).last_hidden_state; mask=enc["attention_mask"].unsqueeze(-1).float()
            cls=h[:,0,:]; mean=(h*mask).sum(1)/mask.sum(1).clamp(min=1e-9)
            mx=(h*mask+(1-mask)*-1e9).max(1).values
            out.append(F.normalize(_proj(torch.cat([cls,mean,mx],-1)),p=2,dim=-1).cpu().numpy())
    return np.vstack(out)
class FoodSafetyPipeline:
    def __init__(self,base_dir):
        self.base_dir=Path(base_dir); self.data_dir=self.base_dir/"data"; self.data_dir.mkdir(exist_ok=True)
        self.model_dir=MD; self.cleaned_csv_path=MD/"cleaned_data.csv"; self.labels_path=MD/"labels_quality.npy"
        self.feature_path=MD/"X_SpanBERT.pkl"; self.state_path=MD/"pipeline_state.json"
        self.default_dataset=self.data_dir/"milk_dataset_for_trasnformer.csv"
        self._state=self._load_state()
    def _load_state(self):
        try: return json.loads(self.state_path.read_text())
        except: return {"dataset_name":self.default_dataset.name,"dataset_path":str(self.default_dataset),"metrics":{},"confusion_matrices":{}}
    def _save_state(self): self.state_path.write_text(json.dumps(self._state,indent=2,default=str))
    def _dataset(self):
        p=Path(self._state.get("dataset_path") or self.default_dataset)
        if not p.exists(): p=self.default_dataset
        if not p.exists(): raise FileNotFoundError("Admin must upload a CSV dataset first.")
        return p
    def save_uploaded_dataset(self,file_storage):
        name=Path(file_storage.filename or "dataset.csv").name
        if not name.lower().endswith(".csv"): raise ValueError("Only CSV datasets are accepted.")
        p=self.data_dir/name; file_storage.save(p); df=pd.read_csv(p)
        # A new upload must never reuse embeddings or classifiers from a different dataset.
        for artifact in [self.cleaned_csv_path, self.labels_path, self.feature_path, MD/"SpanBERT_quality_DT_model.pkl",
                         MD/"SpanBERT_quality_KNN_model.pkl", MD/"SpanBERT_quality_GNB_model.pkl",
                         MD/"SpanBERT_quality_CRLC_model.pkl"]:
            try: artifact.unlink(missing_ok=True)
            except Exception: pass
        self._state.update(dataset_name=name,dataset_path=str(p),metrics={},confusion_matrices={},preprocessed_at=None,features_extracted_at=None,trained_at=None); self._save_state()
        return self.get_dataset_overview()
    def get_dataset_overview(self):
        p=self._dataset(); d=pd.read_csv(p)
        preview=d.head(100).astype(object).where(pd.notna(d.head(100)),None)
        counts=d[TARGET].astype(str).value_counts().to_dict() if TARGET in d else {}
        rows=[{"id":i+1,"name":str(r.get("name") or r.get("product_name") or f"Record {i+1}"),"text":str(r.get("description") or r.get("ingredients") or ""),"allergen":str(r.get("allergen") or r.get("allergens") or "Not provided"),"quality":str(r.get(TARGET) or "Unknown")} for i,r in enumerate(preview.to_dict("records"))]
        return {"filename":p.name,"dataset_name":p.name,"total_rows":len(d),"col_count":len(d.columns),"columns":len(d.columns),"column_names":list(d.columns),"missing_values":int(d.isna().sum().sum()),"missing_cells":int(d.isna().sum().sum()),"duplicate_rows":int(d.duplicated().sum()),"target_column":TARGET,"target_present":TARGET in d,"class_distribution":counts,"class_counts":counts,"rows":rows,"preview":preview.head(8).to_dict("records"),"file_size":p.stat().st_size}
    def run_preprocessing(self):
        raw=pd.read_csv(self._dataset())
        if raw.empty: raise ValueError("Dataset contains no records.")
        if TARGET not in raw: raise ValueError("Dataset must contain the target column 'quality'.")
        cols=[c for c in raw.select_dtypes(include=["object", "string"]).columns if c!=TARGET]
        if not cols: raise ValueError("Dataset must contain a textual description column.")
        d=raw.copy()
        for c in cols:
            tqdm.pandas(desc=f"Preprocessing {c}")
            d["processed_"+c]=d[c].fillna("").progress_apply(clean)
        d.to_csv(self.cleaned_csv_path,index=False)
        enc=LabelEncoder(); y=enc.fit_transform(d[TARGET].astype(str)); np.save(self.labels_path,np.array(enc.classes_),allow_pickle=True)
        texts=d[["processed_"+c for c in cols]].astype(str).agg(" ".join,axis=1).tolist()
        before=" ".join(raw[cols].fillna("").astype(str).agg(" ".join,axis=1))
        after=" ".join(texts)
        comparisons=[{"raw": r, "clean": c, "tokens": c.split()} for r,c in zip(raw[cols].fillna("").astype(str).agg(" ".join,axis=1).head(10),texts[:10])]
        stats={"comparisons":comparisons,"lemmatization_available":_lemmatizer() is not None,"raw_rows":len(raw),"clean_rows":len(d),"missing_before":int(raw.isna().sum().sum()),"missing_after":int(d.isna().sum().sum()),"dups_before":int(raw.duplicated().sum()),"dups_after":int(d.duplicated().sum()),"raw_vocab":len(set(before.lower().split())),"clean_vocab":len(set(after.split())),"avg_raw_tokens":round(len(before.split())/max(1,len(d)),1),"avg_clean_tokens":round(len(after.split())/max(1,len(d)),1),"labels":d[TARGET].value_counts().to_dict(),"target_column":TARGET,"preprocessing_steps":["Lowercasing","Regex tokenization","English stop-word filtering","WordNet lemmatization" if _lemmatizer() else "WordNet unavailable: token filtering only"]}
        self._state.update(preprocessed_at=datetime.utcnow().isoformat(),before_after=stats,metrics={},confusion_matrices={}); self._save_state(); return stats
    def _clean_data(self):
        if not self.cleaned_csv_path.exists(): self.run_preprocessing()
        d=pd.read_csv(self.cleaned_csv_path); cols=[c for c in d if c.startswith("processed_")]
        if not cols: raise ValueError("Processed ingredient text is missing.")
        enc=LabelEncoder(); y=enc.fit_transform(d[TARGET].astype(str)); np.save(self.labels_path,np.array(enc.classes_),allow_pickle=True)
        return d,d[cols].fillna("").astype(str).agg(" ".join,axis=1).tolist(),y,list(enc.classes_)
    def extract_features_preview(self,text,model_name=None):
        spans=[]
        for part in [x.strip() for x in re.split(r"[,;()]+",text) if x.strip()]:
            tag="ADDITIVE/RISK" if re.search(r"ins\s*(211|202|250|102|621)|benzoate|nitrite|tartrazine|preservative|synthetic|sour|rancid|ammonia",part,re.I) else ("ALLERGEN/DAIRY" if re.search(r"soy|wheat|gluten|milk|peanut|egg|nut|allergen",part,re.I) else "BASE/GRAS")
            spans.append({"text":part,"tag":tag,"kind":"additive" if tag=="ADDITIVE/RISK" else ("allergen" if tag=="ALLERGEN/DAIRY" else "entity")})
        v=span_features([clean(text)])[0]
        return {"model_name":"SpanBERT contextual span representation","vector_dim":len(v),"spans":spans,"preview_values":[round(float(x),4) for x in v[:12]]}
    def extract_dataset_features(self,model_name=None):
        d,texts,y,labels=self._clean_data(); X=span_features(texts); joblib.dump(X,self.feature_path,compress=("lzma",3))
        self._state.update(features_extracted_at=datetime.utcnow().isoformat(),embedding_model="SpanBERT",embedding_dim=int(X.shape[1])); self._save_state()
        return {"status":"completed","model_name":"SpanBERT","records_encoded":len(X),"embedding_dim":int(X.shape[1]),"cache_file":self.feature_path.name}
    def _balance(self,X,y):
        u,c=np.unique(y,return_counts=True)
        if len(u)<2:return X,y,"Not required"
        try:
            sm=SMOTE(random_state=42) if c.min()>=6 else RandomOverSampler(random_state=42); a,b=sm.fit_resample(X,y); return a,b,type(sm).__name__
        except:return X,y,"Retained Original"
    def train_models(self,test_size=.3,models=None):
        d,texts,y,labels=self._clean_data()
        if not self.feature_path.exists(): self.extract_dataset_features()
        X=joblib.load(self.feature_path)
        if len(X)!=len(y): self.extract_dataset_features(); X=joblib.load(self.feature_path)
        selected=list(dict.fromkeys(models or ["DT","KNN","GNB","CRLC"]))
        allowed={"DT","KNN","GNB","CRLC"}
        if not selected or any(k not in allowed for k in selected):
            raise ValueError("Select one or more valid models: DT, KNN, GNB, CRLC.")
        X,y,balance=self._balance(X,y); metrics={}; cms={}; reports={}; rocdata={}
        specs={
            "DT":lambda:DecisionTreeClassifier(criterion="entropy",max_depth=12,min_samples_split=4,random_state=42),
            "KNN":lambda:KNeighborsClassifier(n_neighbors=min(5,max(1,int(len(X)*(.7)))),weights="uniform",metric="euclidean",algorithm="brute"),
            "GNB":lambda:GaussianNB(var_smoothing=1e-8),
            "CRLC":lambda:ContextualRuleLearningClassifier(max_rules=50,max_depth=18,min_support=3,min_confidence=.80,random_state=42)
        }
        a,b,c,e=train_test_split(X,y,test_size=test_size,random_state=42,stratify=y)
        logs=["Text preprocessing: tokenization, lemmatization and stop-word filtering","Feature extraction: SpanBERT (CLS + mean-span + max-span; 256 dimensions)",f"Class balancing: {balance}",f"Train/test split: {int((1-test_size)*100)}/{int(test_size*100)}; random_state=42"]
        for key in selected:
            model=specs[key](); model.fit(a,c); pred=model.predict(b)
            try: prob=model.predict_proba(b)
            except: prob=None
            ac=accuracy_score(e,pred); pr=precision_score(e,pred,average="macro",zero_division=0); re_=recall_score(e,pred,average="macro",zero_division=0); f=f1_score(e,pred,average="macro",zero_division=0)
            cm=confusion_matrix(e,pred,labels=np.arange(len(labels))).tolist(); fn=MD/f"SpanBERT_quality_{key}_model.pkl"; joblib.dump(model,fn)
            ra=None
            if prob is not None:
                try: ra=round(float(roc_auc_score(e,prob,multi_class="ovr",average="macro")),4)
                except: pass
            metrics[key]={"name":NAMES[key],"accuracy":round(ac*100,2),"precision":round(pr*100,2),"recall":round(re_*100,2),"f1":round(f*100,2),"roc_auc":ra,"model_file":fn.name}
            cms[key]=cm; reports[key]=classification_report(e,pred,labels=np.arange(len(labels)),target_names=labels,output_dict=True,zero_division=0); rocdata[key]={"y_true":e.tolist(),"y_score":prob.tolist() if prob is not None else None}
            logs.append(f"{NAMES[key]}: Accuracy {ac*100:.2f}% | Precision {pr*100:.2f}% | Recall {re_*100:.2f}% | F1 {f*100:.2f}%")
            self._plot_cm(key,cm,labels)
            if prob is not None:self._plot_roc(key,e,prob,labels)
        self._plot_compare(metrics)
        previous=self._state.get("metrics",{})
        previous.update(metrics)
        old_cms=self._state.get("confusion_matrices",{}); old_cms.update(cms)
        old_reports=self._state.get("classification_reports",{}); old_reports.update(reports)
        old_roc=self._state.get("roc_data",{}); old_roc.update(rocdata)
        self._state.update(trained_at=datetime.utcnow().isoformat(),metrics=previous,confusion_matrices=old_cms,classification_reports=old_reports,roc_data=old_roc); self._save_state()
        return {"status":"completed","labels":labels,"metrics":metrics,"confusion_matrices":cms,"classification_reports":reports,"rules":[],"logs":logs,"balancing":balance,"split":f"{int((1-test_size)*100)}/{int(test_size*100)}","feature_extractor":"SpanBERT","trained_models":selected}
    def _plot_cm(self,key,cm,labels):
        import matplotlib; matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig,ax=plt.subplots(figsize=(6,5)); ax.imshow(cm,cmap="Blues")
        ax.set_xticks(range(len(labels)),labels=labels,rotation=20); ax.set_yticks(range(len(labels)),labels=labels)
        ax.set_xlabel("Predicted");ax.set_ylabel("Actual");ax.set_title(NAMES[key]+" — Confusion Matrix")
        for i,row in enumerate(cm):
            for j,v in enumerate(row):ax.text(j,i,str(v),ha="center",va="center")
        fig.tight_layout();fig.savefig(RD/f"SpanBERT_{key}_quality_confusion_matrix.png",dpi=160);plt.close(fig)
    def _plot_roc(self,key,y,p,labels):
        import matplotlib;matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        try:
            yb=label_binarize(y,classes=np.arange(len(labels)));fig,ax=plt.subplots(figsize=(7,5))
            for i,l in enumerate(labels):
                if i<p.shape[1] and len(np.unique(yb[:,i]))>1:
                    f,t,_=roc_curve(yb[:,i],p[:,i]);ax.plot(f,t,label=str(l))
            ax.plot([0,1],[0,1],"k--");ax.set(xlabel="False Positive Rate",ylabel="True Positive Rate",title=NAMES[key]+" — ROC");ax.legend();fig.tight_layout();fig.savefig(RD/f"SpanBERT_{key}_quality_roc_curve.png",dpi=160);plt.close(fig)
        except:pass
    def _plot_compare(self,m):
        import matplotlib;matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        keys=["accuracy","precision","recall","f1"];fig,ax=plt.subplots(figsize=(9,5));x=np.arange(4);w=.18
        for j,k in enumerate(m):ax.bar(x+(j-1.5)*w,[m[k][v] for v in keys],w,label=NAMES[k])
        ax.set_xticks(x,["Accuracy","Precision","Recall","F1"]);ax.set_ylim(0,100);ax.legend(fontsize=8);fig.tight_layout();fig.savefig(RD/"classifier_performance.png",dpi=160);plt.close(fig)
    def get_evaluation(self):
        if not self._state.get("metrics"):return self.train_models()
        return {"labels":list(np.load(self.labels_path,allow_pickle=True)),"metrics":self._state["metrics"],"confusion_matrices":self._state.get("confusion_matrices",{}),"classification_reports":self._state.get("classification_reports",{}),"trained_at":self._state.get("trained_at"),"split":"70/30","feature_extractor":"SpanBERT"}
    def predict_single(self,text,product_name=""):
        text=str(text or "").strip()
        if not text:raise ValueError("Please enter an ingredient description.")
        if not relevant(text):return {"product_name":product_name or "Unnamed Product","ingredients":text,"quality":"Unrelated / Non-Food","confidence":.99,"model":"Input relevance validation","message":META["unrelated"]["action"],"explanation":{"matched":False,"description":"Input is not related to food ingredients or processing."},"probabilities":{"High":0,"Medium":0,"Low":0},**META["unrelated"]}
        modelpath=MD/"SpanBERT_quality_CRLC_model.pkl"
        if not modelpath.exists():raise RuntimeError("Run preprocessing, feature extraction and model training before prediction.")
        model=joblib.load(modelpath); labels=list(np.load(self.labels_path,allow_pickle=True)); v=span_features([clean(text)])
        idx=int(model.predict(v)[0]); quality=str(labels[idx])
        try:
            p=model.predict_proba(v)[0]; probs={str(labels[i]):float(p[i]) for i in range(min(len(p),len(labels)))}; conf=float(p[idx])
        except:probs={};conf=0.0
        exp=model.explain(v[0],class_names=labels) if hasattr(model,"explain") else {"matched":True,"target_label":quality}
        meta=META.get(quality.lower(),META["medium"])
        return {"product_name":product_name or "Unnamed Product","ingredients":text,"preprocessed_text":clean(text),"quality":quality,"confidence":round(conf,4),"model":"SpanBERT + Contextual Rule Learning Classifier","artifact":modelpath.name,"message":f"Classified as {quality} quality with {conf*100:.1f}% model confidence. {meta['compliance_status']} {meta['action']}","explanation":exp,"probabilities":probs,**meta}
    def predict_batch(self,records):
        out=[]
        for i,r in enumerate(records):
            name=str(r.get("product_name") or r.get("product") or f"Record {i+1}"); ing=str(r.get("ingredients") or r.get("description") or "")
            if not ing.strip():out.append({"row_number":r.get("row_number",i+1),"product_name":name,"ingredients":ing,"quality":"Unavailable","confidence":0,"status":"Failed","error":"Empty ingredients field"});continue
            try:
                p=self.predict_single(ing,name);out.append({"row_number":r.get("row_number",i+1),"product_name":name,"ingredients":ing,"quality":p["quality"],"confidence":p["confidence"],"model":p["model"],"status":"Completed"})
            except Exception as ex:out.append({"row_number":r.get("row_number",i+1),"product_name":name,"ingredients":ing,"quality":"Unavailable","confidence":0,"status":"Failed","error":str(ex)})
        return out
