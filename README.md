<<<<<<< HEAD
# NutriGuard

NutriGuard is a Flask web application for textual ingredient quality grading. The web interface and account/prediction history features are retained; the machine-learning backend follows the supplied desktop workflow.

## Model workflow

1. **Dataset** — upload a CSV containing a text description column and a `quality` target column.
2. **Preprocessing** — lowercase text, regex tokenization, English stop-word filtering, and WordNet lemmatization. Original rows and target labels are retained.
3. **Feature extraction** — SpanBERT contextual representations using CLS, mean-span, and max-span pooling, projected to 256 dimensions.
4. **Class balancing** — SMOTE where class counts allow it; otherwise RandomOverSampler, with original data retained if balancing cannot be applied.
5. **Training** — Decision Tree, K-Nearest Neighbors, Gaussian Naive Bayes, and the proposed Contextual Rule Learning Classifier. Each model uses a stratified 70/30 split with random_state=42, matching the desktop implementation.
6. **Evaluation** — accuracy, macro precision, macro recall, macro F1, confusion matrices, and ROC curves when probabilities are available.
7. **Prediction** — single and batch predictions use the trained proposed classifier and the same SpanBERT feature pipeline.

## Run on Windows

```powershell
cd NutriGuard_Integrated
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python backend\create_admin.py
python backend\app.py
```

Open `http://127.0.0.1:5000`.

## Notes

- Install the dependencies in `requirements.txt`. SpanBERT uses the local Hugging Face cache if available; otherwise the first run needs internet access to obtain `bert-base-uncased`.
- Set `SPANBERT_MODEL_PATH` if the pretrained model is stored in a non-default local directory.
- Set `NUTRIGUARD_SECRET_KEY` before deployment so Flask sessions remain stable and secure.
- The initial project includes the trained classifier artifacts and their matching projection/feature files. Uploading a new dataset invalidates dataset-specific embeddings and classifiers; run preprocessing, feature extraction, and training again.
- The backend expects the target column to be named `quality`.
=======
# nutriguard
NutriGuard is an intelligent food safety analysis system that uses Machine Learning and NLP to extract ingredients, analyze food compositions, and evaluate regulatory safety levels using structured grading matrices for safer and more transparent food processing supply chains.
>>>>>>> d66bc5006c1a76effa8733e1de3b830c3d470f21
