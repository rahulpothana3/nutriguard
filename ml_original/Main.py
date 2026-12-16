# ------------------------------------------------------------------------------
# 1. Standard Library Imports
# ------------------------------------------------------------------------------
import os
import re
import sys
import time
import json
import random
import hashlib
import smtplib
from pathlib import Path
from collections import Counter
from email.mime.text import MIMEText

# Stability environment configurations
os.environ["LOKY_MAX_CPU_COUNT"] = str(os.cpu_count() or 4)
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"

# ------------------------------------------------------------------------------
# 2. GUI / Tkinter Imports
# ------------------------------------------------------------------------------
import tkinter as tk
from tkinter import (
    Button,
    Label,
    Frame,
    Entry,
    Scrollbar,
    Text,
    Menu,
    END,
    filedialog,
    messagebox,
    ttk
)
from PIL import Image, ImageTk

# ------------------------------------------------------------------------------
# 3. LMDB Embedded Database
# ------------------------------------------------------------------------------
import lmdb

# ------------------------------------------------------------------------------
# 4. Data Science, Math & Progress Monitoring
# ------------------------------------------------------------------------------
import numpy as np
import pandas as pd
import joblib
from tqdm import tqdm

# ------------------------------------------------------------------------------
# 5. Natural Language Processing & Stop-words
# ------------------------------------------------------------------------------
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

# ------------------------------------------------------------------------------
# 6. Data Visualization
# ------------------------------------------------------------------------------
import matplotlib.pyplot as plt
import seaborn as sns
from wordcloud import WordCloud

# Strict black styling across all plots
plt.rcParams['text.color'] = 'black'
plt.rcParams['axes.labelcolor'] = 'black'
plt.rcParams['xtick.color'] = 'black'
plt.rcParams['ytick.color'] = 'black'
plt.rcParams['axes.edgecolor'] = 'black'
plt.rcParams['axes.linewidth'] = 1.2

THICK_PALETTE = ["#C0392B", "#E67E22", "#27AE60", "#2980B9", "#8E44AD"]

# ------------------------------------------------------------------------------
# 7. Machine Learning & Deep Learning
# ------------------------------------------------------------------------------
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.tree import DecisionTreeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.naive_bayes import GaussianNB
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from imblearn.over_sampling import SMOTE, RandomOverSampler

import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoTokenizer, AutoModel, BertConfig

# ------------------------------------------------------------------------------
# 8. Custom Project Modules
# ------------------------------------------------------------------------------
from CRLC import ContextualRuleLearningClassifier
from metrics_calculator import MetricsCalculator
from graphs import GraphPlotter
from XAI_Prediction import open_live_safety_grader_xai, Prediction_Proposed_Batch


# ==============================================================================
# GLOBAL CONFIGURATION & DIRECTORIES
# ==============================================================================
PROJECT_TITLE = "Textual Ingredient Extraction and Regulatory Safety Grading Matrices for Food Processing Supply Chains"
ADMIN_ROLE = "Food Processing Supply Chain Regulatory Administrator"
USER_ROLE = "Quality Assurance & Ingredient Safety Specialist"

MODEL_DIR = "model"
RESULTS_DIR = "results"
DB_DIR = "food_safety_lmdb"

os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(DB_DIR, exist_ok=True)

# Target Column explicitly configured as 'quality'
target_cols = ["quality"]

# State variables
metrics_calculator_dict = {}
label_encoders = {}
df = None
X = None
Y_dict = {}
features_dict = {}
labels_dict = {}

# Cached SpanBERT references
_spanbert_tokenizer = None
_spanbert_model = None
_spanbert_proj = None


# ==============================================================================
# LMDB DATABASE LAYER (Embedded Key-Value Storage)
# ==============================================================================
lmdb_env = lmdb.open(DB_DIR, map_size=104857600)  # 100MB storage


def user_get(username):
    """Retrieve user dictionary from LMDB."""
    try:
        with lmdb_env.begin() as txn:
            raw = txn.get(f"user:{username}".encode('utf-8'))
            if raw:
                return json.loads(raw.decode('utf-8'))
    except Exception as e:
        print(f"LMDB get error: {e}")
    return None


def user_exists(username):
    return user_get(username) is not None


def user_add(
    username,
    password_hash,
    role,
    email,
    full_name="",
    contact="",
    organization="",
    department="",
    designation="",
    facility_code="",
    license_id=""
):
    """Store or update user profile in LMDB."""
    try:
        user_record = {
            "username": username,
            "password": password_hash,
            "role": role,
            "email": email,
            "full_name": full_name,
            "contact": contact,
            "organization": organization,
            "department": department,
            "designation": designation,
            "facility_code": facility_code,
            "license_id": license_id,
            "created_at": time.time(),
            "updated_at": time.time()
        }
        with lmdb_env.begin(write=True) as txn:
            txn.put(f"user:{username}".encode('utf-8'), json.dumps(user_record).encode('utf-8'))
        return True
    except Exception as e:
        print(f"LMDB add error: {e}")
        return False


def user_update_password(username, new_password_hash):
    """Update user password hash in LMDB."""
    try:
        user = user_get(username)
        if not user:
            return False
        user["password"] = new_password_hash
        user["updated_at"] = time.time()
        with lmdb_env.begin(write=True) as txn:
            txn.put(f"user:{username}".encode('utf-8'), json.dumps(user).encode('utf-8'))
        return True
    except Exception as e:
        print(f"LMDB password update error: {e}")
        return False


def seed_default_accounts():
    """No default credentials are created; provision accounts explicitly."""
    return None


# Default account seeding intentionally disabled.


# ==============================================================================
# EMAIL OTP & VERIFICATION UTILITIES WITH TERMINAL NOTIFICATION
# ==============================================================================
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
EMAIL_ADDRESS = os.environ.get("NUTRIGUARD_EMAIL_ADDRESS", "")
EMAIL_PASSWORD = os.environ.get("NUTRIGUARD_EMAIL_PASSWORD", "")

EMAIL_SEND_DELAY = 2
LAST_EMAIL_TIME = 0
USE_TEST_MODE = False

generated_otp = ""
otp_time = 0
forgot_username = ""
pending_signup = {}
MAX_OTP_TIME = 300  # 5 minutes


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def generate_otp():
    """Generate 6-digit OTP and print prominently in terminal."""
    global generated_otp, otp_time
    generated_otp = str(random.randint(100000, 999999))
    otp_time = time.time()

    print("\n" + "=" * 65)
    print(f"  >>> [SECURITY AUTHENTICATION] GENERATED OTP: {generated_otp} <<<")
    print("  Valid for 5 minutes. Enter this code into verification dialog.")
    print("=" * 65 + "\n")
    sys.stdout.flush()

    return generated_otp


def otp_expired():
    global otp_time
    return (time.time() - otp_time) > MAX_OTP_TIME


def clear_otp():
    global generated_otp, otp_time
    generated_otp = ""
    otp_time = 0


def send_otp_email(to_email, otp):
    global LAST_EMAIL_TIME
    print(f"\n[TERMINAL NOTIFICATION] Sent Verification OTP: {otp} for recipient: {to_email}")
    sys.stdout.flush()

    subject = f"Verification OTP - {PROJECT_TITLE}"
    body = f"""Hello,

Your One Time Password (OTP) for:
{PROJECT_TITLE}
is:

{otp}

This OTP is valid for 5 minutes.
Food Processing Supply Chain Regulatory Compliance Team.
"""
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = to_email

    if USE_TEST_MODE:
        messagebox.showinfo("Test Mode OTP", f"TEST MODE OTP: {otp}\nEmail: {to_email}")
        return True

    current_time = time.time()
    time_since_last_email = current_time - LAST_EMAIL_TIME
    if time_since_last_email < EMAIL_SEND_DELAY:
        time.sleep(EMAIL_SEND_DELAY - time_since_last_email)

    try:
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.send_message(msg)
        server.quit()
        LAST_EMAIL_TIME = time.time()
        return True
    except Exception as e:
        print(f"OTP Email notice (Fallback active): {e}")
        messagebox.showinfo(
            "Regulatory Security Dispatch",
            f"Notification Dispatch Notice:\n{e}\n\n[TERMINAL NOTIFIED OTP: {otp}]"
        )
        return True


# ==============================================================================
# SPANBERT FEATURE EXTRACTION (Span-Aware Contextual Representation)
# ==============================================================================

def get_spanbert_backbone():
    """Load or initialize Transformer backbone for SpanBERT feature extraction."""
    global _spanbert_tokenizer, _spanbert_model, _spanbert_proj
    if _spanbert_tokenizer is not None and _spanbert_model is not None and _spanbert_proj is not None:
        return _spanbert_tokenizer, _spanbert_model, _spanbert_proj

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    local_bert_path = r"C:\Users\ADVAITHA-AI\.cache\huggingface\hub\models--bert-base-uncased\snapshots\86b5e0934494bd15c9632b12f734a8a67f723594"

    if os.path.exists(local_bert_path):
        print(f"[INFO] Initializing SpanBERT Transformer backbone from local snapshot: {local_bert_path}")
        _spanbert_tokenizer = AutoTokenizer.from_pretrained(local_bert_path, local_files_only=True)
        _spanbert_model = AutoModel.from_pretrained(local_bert_path, local_files_only=True)
    else:
        try:
            print("[INFO] Loading bert-base-uncased for SpanBERT...")
            _spanbert_tokenizer = AutoTokenizer.from_pretrained('bert-base-uncased')
            _spanbert_model = AutoModel.from_pretrained('bert-base-uncased')
        except Exception:
            print("[INFO] Initializing BertConfig for SpanBERT representations...")
            cfg = BertConfig(vocab_size=30522, hidden_size=256, num_hidden_layers=4, num_attention_heads=4)
            _spanbert_tokenizer = AutoTokenizer.from_pretrained('bert-base-uncased', local_files_only=False)
            _spanbert_model = AutoModel.from_config(cfg)

    _spanbert_model.eval()
    _spanbert_model.to(device)

    # SpanBERT projection layer: hidden_size * 3 -> 256
    hidden_size = getattr(_spanbert_model.config, 'hidden_size', 768)
    _spanbert_proj = nn.Linear(3 * hidden_size, 256).to(device)

    proj_path = os.path.join(MODEL_DIR, "spanbert_proj.pt")
    if os.path.exists(proj_path):
        _spanbert_proj.load_state_dict(torch.load(proj_path, map_location=device))
    else:
        torch.manual_seed(42)
        nn.init.orthogonal_(_spanbert_proj.weight)
        torch.save(_spanbert_proj.state_dict(), proj_path)

    _spanbert_proj.eval()

    return _spanbert_tokenizer, _spanbert_model, _spanbert_proj


def SpanBERT_feature_extraction(texts, batch_size=64):
    """
    Extracts SpanBERT span-aware contextual representations.
    Computes boundary token representations and span-level pooling.
    """
    tokenizer, model, proj = get_spanbert_backbone()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    all_embs = []
    total_samples = len(texts)

    for i in tqdm(range(0, total_samples, batch_size), desc="[SpanBERT] Contextual Feature Extraction"):
        batch_texts = [str(t) for t in texts[i:i + batch_size]]
        inputs = tokenizer(
            batch_texts,
            padding=True,
            truncation=True,
            max_length=64,
            return_tensors='pt'
        ).to(device)

        with torch.no_grad():
            outputs = model(**inputs)
            hidden_states = outputs.last_hidden_state
            mask = inputs['attention_mask'].unsqueeze(-1).float()

            cls_rep = hidden_states[:, 0, :]
            sum_span = torch.sum(hidden_states * mask, dim=1)
            mean_span = sum_span / torch.clamp(mask.sum(dim=1), min=1e-9)
            masked_hidden = hidden_states * mask + (1.0 - mask) * -1e9
            max_span, _ = torch.max(masked_hidden, dim=1)

            span_combined = torch.cat([cls_rep, mean_span, max_span], dim=-1)
            span_proj = proj(span_combined)
            span_norm = F.normalize(span_proj, p=2, dim=-1)
            all_embs.append(span_norm.cpu().numpy())

    return np.vstack(all_embs)


def feature_extraction(X_text, is_train=True):
    """Orchestrates SpanBERT feature extraction with caching."""
    x_file = os.path.join(MODEL_DIR, "X_SpanBERT.pkl")

    if is_train:
        if os.path.exists(x_file):
            print(f"[INFO] Loading cached SpanBERT embeddings from {x_file}")
            log_terminal(f"Loading cached SpanBERT embeddings from {x_file}...\n")
            X_feats = joblib.load(x_file)
        else:
            print("[INFO] Computing SpanBERT Contextual embeddings...")
            log_terminal("Extracting SpanBERT Contextual embeddings with batch progress monitoring...\n")
            if main is not None:
                main.update()
            X_feats = SpanBERT_feature_extraction(X_text)
            joblib.dump(X_feats, x_file)
    else:
        log_terminal("Extracting SpanBERT Contextual features for inference...\n")
        if main is not None:
            main.update()
        X_feats = SpanBERT_feature_extraction(X_text)

    return X_feats


# ==============================================================================
# DATA PREPROCESSING
# ==============================================================================

def get_tokens(text_val):
    """Tokenize text into words with regex fallback."""
    return re.findall(r'\b[a-zA-Z0-9]+\b', str(text_val))


def preprocess_data(df_input, save_path=None, target_cols_list=None):
    """Normalizes ingredient text through tokenization, lemmatization and stop-word filtering."""
    global label_encoders
    label_encoders = {}

    df_processed = df_input.copy()
    stop_words = set(ENGLISH_STOP_WORDS)

    try:
        from nltk.stem import WordNetLemmatizer
        lemmatizer = WordNetLemmatizer()
        _ = lemmatizer.lemmatize("milk")
    except Exception:
        lemmatizer = None

    def clean_text(text_val):
        text_val = str(text_val).lower()
        tokens = get_tokens(text_val)
        if lemmatizer:
            try:
                tokens = [lemmatizer.lemmatize(t) for t in tokens if t not in stop_words]
            except Exception:
                tokens = [t for t in tokens if t not in stop_words]
        else:
            tokens = [t for t in tokens if t not in stop_words]
        return ' '.join(tokens)

    # Separate target columns
    target_df = None
    if target_cols_list:
        existing_targets = [col for col in target_cols_list if col in df_processed.columns]
        if existing_targets:
            target_df = df_processed[existing_targets].copy()
            df_processed = df_processed.drop(columns=existing_targets)

    text_columns = df_processed.select_dtypes(include='object').columns
    for col in text_columns:
        print(f"[INFO] Preprocessing ingredient column: '{col}'...")
        tqdm.pandas(desc=f"Preprocessing {col}")
        df_processed[f'processed_{col}'] = df_processed[col].progress_apply(clean_text)

    df_processed.drop(columns=text_columns, inplace=True)

    if target_df is not None:
        for col in target_df.columns:
            df_processed[col] = target_df[col]

    if save_path:
        df_processed.to_csv(save_path, index=False)

    processed_text_cols = [c for c in df_processed.columns if c.startswith('processed_')]
    non_text_cols = [c for c in df_processed.columns if c not in processed_text_cols + (target_cols_list or [])]

    X_text = df_processed[processed_text_cols].astype(str).agg(' '.join, axis=1).tolist()
    if non_text_cols:
        X_numeric = df_processed[non_text_cols].values
        X_out = [f"{t} {' '.join(map(str, num))}" for t, num in zip(X_text, X_numeric)]
    else:
        X_out = X_text

    Y_out_dict = {}
    if target_cols_list:
        for col in target_cols_list:
            if col in df_processed.columns:
                le = LabelEncoder()
                Y_out_dict[col] = le.fit_transform(df_processed[col])
                label_encoders[col] = le

    return X_out, Y_out_dict


# ==============================================================================
# ALGORITHM TRAINING PIPELINE: BASELINE CLASSIFIERS & PROPOSED CRLC
# ==============================================================================

def train_ml_models(Algorithm_prefix, feat_dict, Y_d, algorithm):
    """
    Trains and evaluates classifiers on SpanBERT contextual feature vectors:
      - Decision Tree (DT)
      - K-Nearest Neighbors (KNN)
      - Gaussian Naive Bayes (GNB)
      - Proposed Contextual Rule Learning Classifier (CRLC)
    """
    ml_models = {}

    model_mapping = {
        "DT": DecisionTreeClassifier,
        "KNN": KNeighborsClassifier,
        "GNB": GaussianNB,
        "CRLC": ContextualRuleLearningClassifier
    }

    if algorithm not in model_mapping:
        raise ValueError(f"Unknown algorithm: {algorithm}")

    for target_name, y_encoded in Y_d.items():
        X_mat = feat_dict[target_name]
        model_cls = model_mapping[algorithm]

        model_path = os.path.join(MODEL_DIR, f"{Algorithm_prefix}_{target_name}_{algorithm}_model.pkl")
        algo_name = f"{Algorithm_prefix} {algorithm} [{target_name}]"

        X_train, X_test, y_train, y_test = train_test_split(
            X_mat,
            y_encoded,
            test_size=0.30,
            random_state=42,
            stratify=y_encoded
        )

        # Configured Hyperparameters
        if algorithm == "DT":
            mdl = model_cls(criterion='entropy', max_depth=12, min_samples_split=4, random_state=42)
        elif algorithm == "KNN":
            mdl = model_cls(n_neighbors=6800, weights='uniform', metric='euclidean', algorithm='brute')
        elif algorithm == "GNB":
            mdl = model_cls(var_smoothing=1e-8)
        elif algorithm == "CRLC":
            mdl = model_cls(
                max_rules=50,
                max_depth=18,
                min_support=3,
                min_confidence=0.80,
                random_state=42
            )

        log_terminal(f"Training {algo_name} model...\n")
        if main is not None:
            main.update()

        mdl.fit(X_train, y_train)
        joblib.dump(mdl, model_path)
        log_terminal(f"Saved trained {algo_name} model to {model_path}\n")

        y_pred = mdl.predict(X_test)
        try:
            y_score = mdl.predict_proba(X_test)
        except Exception:
            y_score = None

        if target_name in metrics_calculator_dict:
            metrics_calculator_dict[target_name].calculate_metrics(
                algo_name,
                y_pred,
                y_test,
                y_score
            )

        ml_models[f"{target_name}_{algorithm}"] = mdl

    return ml_models


# ==============================================================================
# TKINTER GUI PALETTE & STYLES (Intense Vibrant Colors & Strict Black Text)
# ==============================================================================
COLOR_BG_MAIN = "#EBF5FB"
COLOR_HEADER_BG = "#5DADE2"
COLOR_CARD_MINT = "#52BE80"
COLOR_CARD_SKY = "#3498DB"
COLOR_CARD_AMBER = "#F5B041"
COLOR_CARD_LAVENDER = "#BB8FCE"
COLOR_CARD_CORAL = "#EC7063"
COLOR_CARD_TEAL = "#48C9B0"
COLOR_CARD_PEACH = "#F8C471"
COLOR_CARD_WHITE = "#FFFFFF"
COLOR_TEXT_BLACK = "#000000"

FONT_TITLE = ("Arial", 12, "bold")
FONT_HEADER = ("Arial", 11, "bold")
FONT_BTN = ("Arial", 10, "bold")
FONT_BODY = ("Arial", 10)
FONT_CONSOLE = ("Consolas", 10)


def log_terminal(msg):
    """Outputs messages to GUI text console if active."""
    global terminal_text
    if 'terminal_text' in globals() and terminal_text:
        terminal_text.insert(END, msg)
        terminal_text.see(END)
    print(msg, end="")


# ==============================================================================
# IMAGE VIEWER POPUP FOR PERFORMANCE VISUALIZATIONS
# ==============================================================================

def show_saved_image(image_filename, window_title="Regulatory Performance Visualization"):
    """Displays generated visualization PNGs in a dedicated dialog."""
    path = os.path.join(RESULTS_DIR, image_filename)
    if not os.path.exists(path):
        messagebox.showwarning("Notice", f"Plot image not found: {image_filename}\nPlease run model evaluations first.")
        return
    win = tk.Toplevel(main)
    win.title(window_title)
    win.geometry("900x680")
    win.config(bg=COLOR_BG_MAIN)
    win.grab_set()

    Label(win, text=window_title, font=FONT_HEADER, bg=COLOR_HEADER_BG, fg=COLOR_TEXT_BLACK, pady=8).pack(fill="x", padx=10, pady=(10, 5))

    try:
        img = Image.open(path)
        img = img.resize((840, 580), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(img)
        lbl = Label(win, image=photo, bg=COLOR_BG_MAIN)
        lbl.image = photo
        lbl.pack(padx=10, pady=10)
    except Exception as e:
        Label(win, text=f"Error displaying image: {e}", font=FONT_BODY, bg=COLOR_BG_MAIN, fg="red").pack(pady=20)


# ==============================================================================
# CORE WORKFLOW ACTIONS
# ==============================================================================

def upload_dataset():
    """Load dataset from CSV file."""
    global file_path, df
    terminal_text.delete('1.0', END)
    file_path = filedialog.askopenfilename(initialdir="Dataset", filetypes=[("CSV files", "*.csv")])
    if not file_path:
        return

    df = pd.read_csv(file_path)
    log_terminal("======================================================================\n")
    log_terminal(f"  DATASET LOADED SUCCESSFULLY: {os.path.basename(file_path)}\n")
    log_terminal("======================================================================\n")
    log_terminal(f"Total Rows   : {len(df)}\n")
    log_terminal(f"Total Columns: {len(df.columns)}\n")
    log_terminal(f"Columns List : {list(df.columns)}\n\n")
    log_terminal("Dataset Sample Preview:\n")
    log_terminal(str(df.head(5)) + "\n\n")

    if 'quality' in df.columns:
        log_terminal("Regulatory Safety Grade Distribution (quality):\n")
        log_terminal(str(df['quality'].value_counts()) + "\n\n")


def Preprocess_Dataset_button():
    """Execute preprocessing on dataset."""
    global df, X, Y_dict, metrics_calculator_dict, target_cols
    terminal_text.delete('1.0', END)

    if df is None:
        default_file = os.path.join("Dataset", "milk_dataset_for_trasnformer.csv")
        if os.path.exists(default_file):
            df = pd.read_csv(default_file)
            log_terminal(f"Loaded default dataset from {default_file}\n")
        else:
            messagebox.showwarning("Warning", "Please upload the dataset first.")
            return

    target_cols = ["quality"]
    log_terminal("Starting Preprocessing (Tokenization, Lemmatization, Stop-word removal)...\n")
    if main is not None:
        main.update()

    X, Y_dict = preprocess_data(
        df,
        save_path=os.path.join(MODEL_DIR, "cleaned_data.csv"),
        target_cols_list=target_cols
    )

    metrics_calculator_dict = {}
    log_terminal("Target Column Configured: 'quality'\n\n")
    log_terminal("Extracted Regulatory Safety Grade Classes:\n")

    for col, le in label_encoders.items():
        labels = list(le.classes_)
        log_terminal(f"Target: {col}\n")
        for idx, class_name in enumerate(labels):
            log_terminal(f"  [{idx}] -> {class_name}\n")
        log_terminal("\n")

        label_file = os.path.join(MODEL_DIR, f"labels_{col}.npy")
        np.save(label_file, np.array(labels), allow_pickle=True)
        metrics_calculator_dict[col] = MetricsCalculator(labels, text_widget=terminal_text)

    log_terminal("Preprocessed text and label encodings saved successfully to model/\n\n")


def eda_nlp_analysis():
    """Interactive EDA NLP Graph Explorer Window."""
    global df, X, Y_dict
    if X is None or len(X) == 0:
        cleaned_path = os.path.join(MODEL_DIR, "cleaned_data.csv")
        if os.path.exists(cleaned_path):
            df_c = pd.read_csv(cleaned_path)
            if 'processed_description' in df_c.columns:
                X = df_c['processed_description'].astype(str).tolist()
            elif 'description' in df_c.columns:
                X = df_c['description'].astype(str).tolist()
        else:
            messagebox.showwarning("Warning", "Please upload and preprocess the dataset first.")
            return

    eda_win = tk.Toplevel(main) if main else tk.Toplevel()
    eda_win.title("Interactive EDA – Textual Ingredient Graph Explorer")
    eda_win.geometry("620x400")
    eda_win.resizable(False, False)
    eda_win.config(bg=COLOR_CARD_SKY)
    eda_win.grab_set()

    Label(
        eda_win,
        text="Interactive EDA – Textual Ingredient & Safety Matrix Explorer",
        font=FONT_HEADER,
        bg=COLOR_CARD_SKY,
        fg=COLOR_TEXT_BLACK,
        pady=8
    ).pack()

    all_tokens = [word for doc in X for word in get_tokens(doc)]
    word_freq = Counter(all_tokens)

    def render_wordcloud():
        wc = WordCloud(width=800, height=400, max_words=100, background_color='white').generate_from_frequencies(word_freq)
        fig, ax = plt.subplots(figsize=(10, 5))
        ax.imshow(wc, interpolation='bilinear')
        ax.axis('off')
        ax.set_title("Food Ingredient Formulations – Top 100 Keyword Cloud", fontsize=13, fontweight='heavy', color='black')
        plt.tight_layout()
        plt.show()

    def render_top_words():
        common = word_freq.most_common(20)
        words, counts = zip(*common)
        fig, ax = plt.subplots(figsize=(10, 5))
        sns.barplot(x=list(counts), y=list(words), palette="Blues_r", edgecolor="black", linewidth=1.5, ax=ax)
        ax.set_title("Top 20 Most Frequent Ingredient Descriptors", fontsize=13, fontweight='heavy', color='black')
        ax.set_xlabel("Frequency Count", color='black', fontweight='bold')
        ax.set_ylabel("Ingredient Term", color='black', fontweight='bold')
        plt.tight_layout()
        plt.show()

    def render_doc_length():
        doc_lengths = [len(get_tokens(doc)) for doc in X]
        fig, ax = plt.subplots(figsize=(10, 5))
        sns.histplot(doc_lengths, bins=20, kde=True, color='#2980B9', edgecolor='black', linewidth=1.2, ax=ax)
        ax.set_title("Distribution of Ingredient Description Lengths (Word Count)", fontsize=13, fontweight='heavy', color='black')
        ax.set_xlabel("Words per Formulation Description", color='black', fontweight='bold')
        ax.set_ylabel("Frequency", color='black', fontweight='bold')
        plt.tight_layout()
        plt.show()

    def render_pos_tags():
        try:
            from nltk import pos_tag
            all_pos = [tag for _, tag in pos_tag(all_tokens[:2000])]
        except Exception:
            all_pos = ['NN' if len(w) > 4 else 'JJ' for w in all_tokens[:2000]]
        pos_counts = Counter(all_pos).most_common(15)
        tags, freqs = zip(*pos_counts)
        fig, ax = plt.subplots(figsize=(10, 5))
        sns.barplot(x=list(tags), y=list(freqs), palette="Greens_r", edgecolor="black", linewidth=1.5, ax=ax)
        ax.set_title("Part of Speech (POS) Tag Frequency in Ingredient Descriptions", fontsize=13, fontweight='heavy', color='black')
        ax.set_xlabel("POS Tag", color='black', fontweight='bold')
        ax.set_ylabel("Frequency", color='black', fontweight='bold')
        plt.xticks(rotation=45, color='black', fontweight='bold')
        plt.tight_layout()
        plt.show()

    def render_bigrams():
        from nltk.util import ngrams
        bigrams_list = list(ngrams(all_tokens, 2))
        bigram_freq = Counter(bigrams_list).most_common(15)
        labels = [' '.join(b) for b, _ in bigram_freq]
        counts = [c for _, c in bigram_freq]
        fig, ax = plt.subplots(figsize=(10, 5))
        sns.barplot(x=counts, y=labels, palette="Purples_r", edgecolor="black", linewidth=1.5, ax=ax)
        ax.set_title("Top 15 Contextual Bigrams in Ingredient Descriptions", fontsize=13, fontweight='heavy', color='black')
        ax.set_xlabel("Count", color='black', fontweight='bold')
        plt.tight_layout()
        plt.show()

    def render_class_distribution():
        lbl_file = os.path.join(MODEL_DIR, "labels_quality.npy")
        clean_file = os.path.join(MODEL_DIR, "cleaned_data.csv")
        if os.path.exists(clean_file):
            df_c = pd.read_csv(clean_file)
            if 'quality' in df_c.columns:
                counts = df_c['quality'].value_counts()
                fig, ax = plt.subplots(figsize=(8, 5))
                palette = ["#27AE60", "#C0392B", "#E67E22"]
                sns.barplot(x=counts.index, y=counts.values, palette=palette, edgecolor='black', linewidth=1.5, ax=ax)
                for p in ax.patches:
                    ax.annotate(f'{int(p.get_height())}', (p.get_x() + p.get_width() / 2, p.get_height()),
                                ha='center', va='bottom', fontsize=10, fontweight='heavy', color='black')
                ax.set_title("Multi-Class Regulatory Safety Grade Distribution (quality)", fontsize=13, fontweight='heavy', color='black')
                ax.set_xlabel("Regulatory Quality Grade", color='black', fontweight='bold')
                ax.set_ylabel("Record Count", color='black', fontweight='bold')
                plt.tight_layout()
                plt.show()

    def render_stopword_ratio():
        sw = set(ENGLISH_STOP_WORDS)
        stop_count = sum(1 for t in all_tokens if t.lower() in sw)
        content_count = len(all_tokens) - stop_count
        fig, ax = plt.subplots(figsize=(6, 6))
        ax.pie([stop_count, content_count], labels=['Common Stop Words', 'Informative Ingredient Descriptors'],
               autopct='%1.1f%%', colors=['#E67E22', '#27AE60'], startangle=140,
               textprops={'fontsize': 10, 'color': 'black', 'weight': 'heavy'},
               wedgeprops={'edgecolor': 'black', 'linewidth': 1.5})
        ax.set_title("Stop Words vs. Informative Ingredient Descriptors Ratio", fontsize=13, fontweight='heavy', color='black')
        plt.tight_layout()
        plt.show()

    options = [
        "WordCloud – Ingredient Descriptors",
        "Top Frequent Words (Bar Chart)",
        "Ingredient Description Length Distribution",
        "POS Tag Linguistic Frequency",
        "Contextual Bigram Phrases",
        "Multi-Class Regulatory Quality Distribution",
        "Stop Words vs. Informative Terms"
    ]
    funcs = {
        options[0]: render_wordcloud,
        options[1]: render_top_words,
        options[2]: render_doc_length,
        options[3]: render_pos_tags,
        options[4]: render_bigrams,
        options[5]: render_class_distribution,
        options[6]: render_stopword_ratio,
    }

    Label(eda_win, text="Select EDA Graph Option:", font=FONT_BTN, bg=COLOR_CARD_SKY, fg=COLOR_TEXT_BLACK).pack(pady=(10, 2))
    combo_var = tk.StringVar(value=options[0])
    combo = ttk.Combobox(eda_win, textvariable=combo_var, values=options, state="readonly", width=44, font=FONT_BODY)
    combo.pack(padx=20, pady=8)

    def on_show():
        funcs[combo_var.get()]()

    btn_frame = Frame(eda_win, bg=COLOR_CARD_SKY)
    btn_frame.pack(pady=15)

    Button(btn_frame, text="  Render Selected Graph  ", command=on_show, font=FONT_BTN,
           bg=COLOR_CARD_MINT, fg=COLOR_TEXT_BLACK, relief="raised", padx=12, pady=5).grid(row=0, column=0, padx=8)

    Button(btn_frame, text="  Close  ", command=eda_win.destroy, font=FONT_BTN,
           bg=COLOR_CARD_CORAL, fg=COLOR_TEXT_BLACK, relief="raised", padx=12, pady=5).grid(row=0, column=1, padx=8)


def feature_extraction_button():
    """Extract SpanBERT contextual representations and balance classes."""
    global X, features_dict, labels_dict, target_cols
    terminal_text.delete('1.0', END)

    if X is None or len(X) == 0:
        cleaned_path = os.path.join(MODEL_DIR, "cleaned_data.csv")
        if os.path.exists(cleaned_path):
            df_c = pd.read_csv(cleaned_path)
            X = df_c['processed_description'].astype(str).tolist()
            le = LabelEncoder()
            Y_dict["quality"] = le.fit_transform(df_c['quality'])
            label_encoders["quality"] = le
        else:
            messagebox.showwarning("Warning", "Please preprocess the dataset first.")
            return

    log_terminal("======================================================================\n")
    log_terminal("  SPANBERT FEATURE EXTRACTION (Span-Aware Contextual Representation)\n")
    log_terminal("======================================================================\n")
    features = feature_extraction(X, is_train=True)

    original_features = {}
    original_labels = {}

    for i, (key, y) in enumerate(Y_dict.items(), start=1):
        original_features[f'features{i}'] = features
        original_labels[f'Y{i}'] = y
        log_terminal(f"Target '{key}' Extracted SpanBERT feature shape: {features.shape}\n")

    resampled_features = {}
    resampled_labels = {}

    target_cols = ["quality"]
    for idx, name in enumerate(target_cols, start=1):
        X_target = original_features[f'features{idx}']
        y_target = original_labels[f'Y{idx}']

        classes_before, counts_before = np.unique(y_target, return_counts=True)
        min_class_count = np.min(counts_before)

        try:
            sampler = SMOTE(random_state=42) if min_class_count >= 6 else RandomOverSampler(random_state=42)
            X_res, y_res = sampler.fit_resample(X_target, y_target)
            sampler_name = type(sampler).__name__
        except Exception:
            X_res, y_res = X_target, y_target
            sampler_name = "Retained Original"

        resampled_features[name] = X_res
        resampled_labels[name] = y_res
        classes_after, counts_after = np.unique(y_res, return_counts=True)

        log_terminal(f"Class Balancing applied: {sampler_name} for '{name}'\n")
        log_terminal(f"  Shape: {X_res.shape}, Class counts: {dict(zip(classes_after, counts_after))}\n\n")

    features_dict = resampled_features
    labels_dict = resampled_labels
    log_terminal("SpanBERT Contextual Feature Extraction & Balancing Completed Successfully!\n")


def existing_classifier1():
    """Decision Tree (DT) Classifier."""
    terminal_text.delete('1.0', END)
    global features_dict, labels_dict
    ensure_features_loaded()
    if not features_dict or not labels_dict:
        messagebox.showwarning("Warning", "Please run SpanBERT Feature Extraction first.")
        return
    train_ml_models("SpanBERT", features_dict, labels_dict, "DT")


def existing_classifier2():
    """K-Nearest Neighbors (KNN) Classifier."""
    terminal_text.delete('1.0', END)
    global features_dict, labels_dict
    ensure_features_loaded()
    if not features_dict or not labels_dict:
        messagebox.showwarning("Warning", "Please run SpanBERT Feature Extraction first.")
        return
    train_ml_models("SpanBERT", features_dict, labels_dict, "KNN")


def existing_classifier3():
    """Gaussian Naive Bayes (GNB) Classifier."""
    terminal_text.delete('1.0', END)
    global features_dict, labels_dict
    ensure_features_loaded()
    if not features_dict or not labels_dict:
        messagebox.showwarning("Warning", "Please run SpanBERT Feature Extraction first.")
        return
    train_ml_models("SpanBERT", features_dict, labels_dict, "GNB")


def final_classifier():
    """Proposed Contextual Rule Learning Classifier (CRLC) from CRLC.py."""
    terminal_text.delete('1.0', END)
    global features_dict, labels_dict
    ensure_features_loaded()
    if not features_dict or not labels_dict:
        messagebox.showwarning("Warning", "Please run SpanBERT Feature Extraction first.")
        return
    log_terminal("======================================================================\n")
    log_terminal("  PROPOSED LOGIC: CONTEXTUAL RULE LEARNING CLASSIFIER (CRLC.py)\n")
    log_terminal("======================================================================\n")
    train_ml_models("SpanBERT", features_dict, labels_dict, "CRLC")


def ensure_features_loaded():
    """Helper to load precomputed features and labels if memory was cleared."""
    global features_dict, labels_dict, metrics_calculator_dict
    feat_path = os.path.join(MODEL_DIR, "X_SpanBERT.pkl")
    clean_path = os.path.join(MODEL_DIR, "cleaned_data.csv")
    label_path = os.path.join(MODEL_DIR, "labels_quality.npy")

    if not features_dict and os.path.exists(feat_path) and os.path.exists(clean_path):
        X_loaded = joblib.load(feat_path)
        df_c = pd.read_csv(clean_path)
        if 'quality' in df_c.columns:
            le = LabelEncoder()
            y_loaded = le.fit_transform(df_c['quality'])
            label_encoders['quality'] = le
            sampler = SMOTE(random_state=42)
            X_bal, y_bal = sampler.fit_resample(X_loaded, y_loaded)
            features_dict['quality'] = X_bal
            labels_dict['quality'] = y_bal
            if os.path.exists(label_path):
                labels_arr = np.load(label_path, allow_pickle=True)
                metrics_calculator_dict['quality'] = MetricsCalculator(labels_arr, text_widget=terminal_text)


def graph():
    """Display comprehensive comparative performance table and bar charts."""
    terminal_text.delete('1.0', END)
    global metrics_calculator_dict, target_cols

    target_name = "quality"
    label_path = os.path.join(MODEL_DIR, "labels_quality.npy")
    clean_path = os.path.join(MODEL_DIR, "cleaned_data.csv")
    feat_path = os.path.join(MODEL_DIR, "X_SpanBERT.pkl")

    has_data = bool(metrics_calculator_dict and any(not calc.metrics_df.empty for calc in metrics_calculator_dict.values()))

    if not has_data and os.path.exists(label_path) and os.path.exists(clean_path) and os.path.exists(feat_path):
        try:
            labels_arr = np.load(label_path, allow_pickle=True)
            df_c = pd.read_csv(clean_path)
            X_saved = joblib.load(feat_path)
            le = LabelEncoder()
            y_saved = le.fit_transform(df_c['quality'])
            sampler = SMOTE(random_state=42)
            X_bal, y_bal = sampler.fit_resample(X_saved, y_saved)
            _, X_te, _, y_te = train_test_split(X_bal, y_bal, test_size=0.30, random_state=42, stratify=y_bal)

            calc = MetricsCalculator(labels_arr, text_widget=terminal_text)
            rows = []
            for algo in ["DT", "KNN", "GNB", "CRLC"]:
                m_file = os.path.join(MODEL_DIR, f"SpanBERT_quality_{algo}_model.pkl")
                if os.path.exists(m_file):
                    mdl = joblib.load(m_file)
                    y_pred = mdl.predict(X_te)
                    a = accuracy_score(y_te, y_pred) * 100
                    p = precision_score(y_te, y_pred, average='macro', zero_division=0) * 100
                    r = recall_score(y_te, y_pred, average='macro', zero_division=0) * 100
                    f = f1_score(y_te, y_pred, average='macro', zero_division=0) * 100
                    rows.append({
                        'Algorithm': f"SpanBERT {algo} [quality]",
                        'Accuracy': a,
                        'Precision': p,
                        'Recall': r,
                        'F1-Score': f
                    })
            if rows:
                calc.metrics_df = pd.DataFrame(rows)
                metrics_calculator_dict['quality'] = calc
                has_data = True
        except Exception as e:
            print(f"Notice loading saved models: {e}")

    if not has_data:
        messagebox.showwarning("Notice", "Please train the algorithms (DT, KNN, GNB, CRLC) first.")
        return

    for target_name, calculator in metrics_calculator_dict.items():
        if calculator.metrics_df.empty:
            continue

        df_h = calculator.metrics_df[['Algorithm', 'Accuracy', 'Precision', 'Recall', 'F1-Score']].copy().round(2)
        log_terminal("======================================================================\n")
        log_terminal(f"  COMPARATIVE PERFORMANCE EVALUATION [{target_name.upper()}]\n")
        log_terminal("======================================================================\n\n")

        df_clean = df_h.copy()
        df_clean['Algorithm'] = df_clean['Algorithm'].str.replace(r'\s*\[.*?\]', '', regex=True)
        log_terminal(df_clean.to_string(index=False))
        log_terminal("\n\n" + "=" * 70 + "\n\n")

        plotter = GraphPlotter(df_clean, calculator.class_performance_dfs)
        plotter.plot_overall_metrics()


def open_live_safety_grader():
    """Interactive Live Ingredient Safety Grading & Regulatory Compliance Console."""
    return open_live_safety_grader_xai(parent=main, terminal_callback=log_terminal)


def Prediction():
    """Batch Regulatory Safety Grading & Supply Chain Inspection Dashboard."""
    return Prediction_Proposed_Batch(parent=main, terminal_callback=log_terminal)


# ==============================================================================
# AUTHENTICATION: SIGNUP & LOGIN WITH 12 FOOD PROCESSING SUPPLY CHAIN FIELDS
# ==============================================================================

def signup(role):
    """Registration window featuring comprehensive food processing supply chain fields."""
    signup_window = tk.Toplevel(main) if main else tk.Tk()
    signup_window.title(f"{role} Registration")
    signup_window.geometry("580x720")
    signup_window.resizable(False, False)
    signup_window.config(bg=COLOR_BG_MAIN)

    Label(
        signup_window,
        text=f"{role} – Supply Chain Enterprise Onboarding",
        font=FONT_HEADER,
        bg=COLOR_HEADER_BG,
        fg=COLOR_TEXT_BLACK,
        pady=8
    ).pack(fill="x", padx=10, pady=(10, 5))

    form_frame = Frame(signup_window, bg=COLOR_BG_MAIN)
    form_frame.pack(padx=20, pady=5, fill="both", expand=True)

    lbl_f = ("Arial", 9, "bold")
    ent_f = ("Arial", 9)

    Label(form_frame, text="Full Name *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=0, column=0, sticky="w", pady=3)
    fullname_entry = Entry(form_frame, width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    fullname_entry.grid(row=0, column=1, pady=3, padx=5)

    Label(form_frame, text="Corporate Email *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=1, column=0, sticky="w", pady=3)
    email_entry = Entry(form_frame, width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    email_entry.grid(row=1, column=1, pady=3, padx=5)

    Label(form_frame, text="Contact / Phone *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=2, column=0, sticky="w", pady=3)
    contact_entry = Entry(form_frame, width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    contact_entry.grid(row=2, column=1, pady=3, padx=5)

    Label(form_frame, text="Processing Enterprise *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=3, column=0, sticky="w", pady=3)
    org_entry = Entry(form_frame, width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    org_entry.insert(0, "Apex Food Processing Supply Chain Consortium")
    org_entry.grid(row=3, column=1, pady=3, padx=5)

    Label(form_frame, text="Department *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=4, column=0, sticky="w", pady=3)
    dept_combo = ttk.Combobox(
        form_frame,
        width=32,
        font=ent_f,
        state="readonly",
        values=[
            "Regulatory Affairs & Standards Compliance",
            "Quality Assurance & Formulation Inspection",
            "Ingredient Safety & Biochemical Testing",
            "Supply Chain Quality Audit & Biosecurity",
            "Continuous Dairy & Food Processing Operations"
        ]
    )
    dept_combo.set("Regulatory Affairs & Standards Compliance" if "Admin" in role else "Quality Assurance & Formulation Inspection")
    dept_combo.grid(row=4, column=1, pady=3, padx=5)

    Label(form_frame, text="Designation *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=5, column=0, sticky="w", pady=3)
    desig_combo = ttk.Combobox(
        form_frame,
        width=32,
        font=ent_f,
        state="readonly",
        values=[
            "Food Processing Supply Chain Regulatory Administrator",
            "Quality Assurance & Ingredient Safety Specialist",
            "Senior Food Safety & Biosecurity Auditor",
            "Lead Food Technologist & QA Director"
        ]
    )
    desig_combo.set("Food Processing Supply Chain Regulatory Administrator" if "Admin" in role else "Quality Assurance & Ingredient Safety Specialist")
    desig_combo.grid(row=5, column=1, pady=3, padx=5)

    Label(form_frame, text="Processing Facility *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=6, column=0, sticky="w", pady=3)
    facility_combo = ttk.Combobox(
        form_frame,
        width=32,
        font=ent_f,
        state="readonly",
        values=[
            "Central Inspection Hub - Plant 01",
            "Processing Facility Unit-4 (Dairy & Formulations)",
            "Quarantine & Biosecurity Depot-9",
            "Regional Supply Chain Receiving Bay-2"
        ]
    )
    facility_combo.set("Central Inspection Hub - Plant 01" if "Admin" in role else "Processing Facility Unit-4 (Dairy & Formulations)")
    facility_combo.grid(row=6, column=1, pady=3, padx=5)

    Label(form_frame, text="Regulatory License ID *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=7, column=0, sticky="w", pady=3)
    lic_entry = Entry(form_frame, width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    lic_entry.insert(0, f"FSSAI/FDA-REG-{random.randint(10000, 99999)}")
    lic_entry.grid(row=7, column=1, pady=3, padx=5)

    Label(form_frame, text="Username *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=8, column=0, sticky="w", pady=3)
    username_entry = Entry(form_frame, width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    username_entry.grid(row=8, column=1, pady=3, padx=5)

    Label(form_frame, text="Password *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=9, column=0, sticky="w", pady=3)
    password_entry = Entry(form_frame, show="*", width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    password_entry.grid(row=9, column=1, pady=3, padx=5)

    Label(form_frame, text="Confirm Password *", font=lbl_f, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).grid(row=10, column=0, sticky="w", pady=3)
    confirm_pw_entry = Entry(form_frame, show="*", width=34, font=ent_f, fg=COLOR_TEXT_BLACK)
    confirm_pw_entry.grid(row=10, column=1, pady=3, padx=5)

    def register_user():
        fullname = fullname_entry.get().strip()
        email = email_entry.get().strip()
        contact = contact_entry.get().strip()
        org = org_entry.get().strip()
        dept = dept_combo.get().strip()
        desig = desig_combo.get().strip()
        facility = facility_combo.get().strip()
        lic_id = lic_entry.get().strip()
        username = username_entry.get().strip()
        password = password_entry.get().strip()
        confirm_pw = confirm_pw_entry.get().strip()

        if not (fullname and email and contact and username and password and confirm_pw):
            messagebox.showerror("Error", "All required fields marked with * must be filled.", parent=signup_window)
            return

        if password != confirm_pw:
            messagebox.showerror("Error", "Passwords do not match.", parent=signup_window)
            return

        if user_exists(username):
            messagebox.showerror("Error", "Username already exists in LMDB.", parent=signup_window)
            return

        global pending_signup
        pending_signup = {
            "username": username,
            "password": password,
            "role": role,
            "email": email,
            "full_name": fullname,
            "contact": contact,
            "organization": org,
            "department": dept,
            "designation": desig,
            "facility_code": facility,
            "license_id": lic_id
        }

        otp = generate_otp()
        send_otp_email(email, otp)
        signup_window.destroy()
        verify_signup_otp_window()

    Button(
        signup_window,
        text="  Submit Regulatory Registration  ",
        command=register_user,
        bg=COLOR_CARD_MINT,
        fg=COLOR_TEXT_BLACK,
        font=FONT_BTN,
        relief="raised",
        padx=10,
        pady=5
    ).pack(pady=10)


def verify_signup_otp_window():
    otp_win = tk.Toplevel(main) if main else tk.Tk()
    otp_win.title("Supply Chain Regulatory OTP Verification")
    otp_win.geometry("400x240")
    otp_win.config(bg=COLOR_BG_MAIN)

    Label(otp_win, text="Enter Security Verification OTP", font=FONT_HEADER, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(pady=12)
    otp_entry = Entry(otp_win, width=22, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    otp_entry.pack(pady=5)

    def do_verify():
        global pending_signup
        if otp_expired():
            messagebox.showerror("Error", "OTP Expired. Please sign up again.", parent=otp_win)
            otp_win.destroy()
            clear_otp()
            return

        if otp_entry.get().strip() != generated_otp:
            messagebox.showerror("Error", "Incorrect OTP.", parent=otp_win)
            return

        user_add(
            username=pending_signup["username"],
            password_hash=hash_password(pending_signup["password"]),
            role=pending_signup["role"],
            email=pending_signup["email"],
            full_name=pending_signup.get("full_name", ""),
            contact=pending_signup.get("contact", ""),
            organization=pending_signup.get("organization", ""),
            department=pending_signup.get("department", ""),
            designation=pending_signup.get("designation", ""),
            facility_code=pending_signup.get("facility_code", ""),
            license_id=pending_signup.get("license_id", "")
        )

        messagebox.showinfo("Success", f"{pending_signup['role']} registered successfully in LMDB!", parent=otp_win)
        pending_signup = {}
        clear_otp()
        otp_win.destroy()

    Button(
        otp_win,
        text="  Verify & Activate Account  ",
        command=do_verify,
        bg=COLOR_CARD_MINT,
        fg=COLOR_TEXT_BLACK,
        font=FONT_BTN,
        relief="raised",
        padx=10,
        pady=5
    ).pack(pady=15)


def login(role):
    """Login verification for Administrator and QA Specialist roles."""
    login_win = tk.Toplevel(main) if main else tk.Tk()
    login_win.title(f"{role} Access Verification")
    login_win.geometry("460x420")
    login_win.resizable(False, False)
    login_win.config(bg=COLOR_BG_MAIN)

    Label(
        login_win,
        text=f"{role} Login",
        font=FONT_HEADER,
        bg=COLOR_HEADER_BG,
        fg=COLOR_TEXT_BLACK,
        pady=8
    ).pack(fill="x", padx=10, pady=(10, 8))

    frame = Frame(login_win, bg=COLOR_BG_MAIN)
    frame.pack(padx=20, pady=5)

    Label(frame, text="Username / Regulatory ID:", font=FONT_BTN, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=2)
    username_entry = Entry(frame, width=34, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    username_entry.pack(pady=3)

    Label(frame, text="Password:", font=FONT_BTN, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=2)
    password_entry = Entry(frame, show="*", width=34, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    password_entry.pack(pady=3)

    Label(frame, text="Processing Facility Code:", font=FONT_BTN, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=2)
    facility_entry = Entry(frame, width=34, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    facility_entry.insert(0, "Central Inspection Hub - Plant 01" if "Admin" in role else "Processing Facility Unit-4 (Dairy)")
    facility_entry.pack(pady=3)

    captcha_code = str(random.randint(1000, 9999))
    Label(frame, text=f"Security Verification Code [{captcha_code}]:", font=FONT_BTN, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=2)
    captcha_entry = Entry(frame, width=34, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    captcha_entry.insert(0, captcha_code)
    captcha_entry.pack(pady=3)

    if "Admin" in role:
        username_entry.insert(0, "admin")
        password_entry.insert(0, "")
    else:
        username_entry.insert(0, "qa_officer")
        password_entry.insert(0, "")

    def verify_login():
        u = username_entry.get().strip()
        p = password_entry.get().strip()
        c = captcha_entry.get().strip()

        if not u or not p or not c:
            messagebox.showerror("Error", "Please fill in all credentials.", parent=login_win)
            return

        if c != captcha_code:
            messagebox.showerror("Error", "Security verification code mismatch.", parent=login_win)
            return

        user = user_get(u)
        if not user:
            messagebox.showerror("Error", "User not found in LMDB.", parent=login_win)
            return

        if user["password"] == hash_password(p) and user["role"] == role:
            messagebox.showinfo("Success", f"{role} Login Successful!", parent=login_win)
            login_win.destroy()
            if "Admin" in role:
                show_admin_dashboard()
            else:
                show_user_dashboard()
        else:
            messagebox.showerror("Error", "Invalid credentials or unauthorized role.", parent=login_win)

    Button(
        login_win,
        text="  Secure Regulatory Login  ",
        command=verify_login,
        bg=COLOR_CARD_MINT,
        fg=COLOR_TEXT_BLACK,
        font=FONT_BTN,
        relief="raised",
        padx=12,
        pady=5
    ).pack(pady=10)

    Button(
        login_win,
        text="Forgot Password?",
        command=forgot_password,
        bd=0,
        bg=COLOR_BG_MAIN,
        fg=COLOR_TEXT_BLACK,
        font=("Arial", 9, "underline"),
        cursor="hand2"
    ).pack()


def forgot_password():
    fp_win = tk.Toplevel(main) if main else tk.Tk()
    fp_win.title("Password Reset – Food Processing Supply Chain")
    fp_win.geometry("400x240")
    fp_win.config(bg=COLOR_BG_MAIN)

    Label(fp_win, text="Reset Password", font=FONT_HEADER, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(pady=12)
    Label(fp_win, text="Enter Username:", font=FONT_BODY, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack()
    user_ent = Entry(fp_win, width=28, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    user_ent.pack(pady=5)

    def send_reset_otp():
        global forgot_username
        u = user_ent.get().strip()
        user = user_get(u)
        if not user:
            messagebox.showerror("Error", "Username not found in LMDB.", parent=fp_win)
            return

        forgot_username = u
        otp = generate_otp()
        send_otp_email(user["email"], otp)
        fp_win.destroy()
        reset_otp_verify_window()

    Button(fp_win, text="Send OTP", command=send_reset_otp, bg=COLOR_CARD_SKY, fg=COLOR_TEXT_BLACK, font=FONT_BTN).pack(pady=12)


def reset_otp_verify_window():
    otp_win = tk.Toplevel(main) if main else tk.Tk()
    otp_win.title("Verify Reset OTP")
    otp_win.geometry("400x240")
    otp_win.config(bg=COLOR_BG_MAIN)

    Label(otp_win, text="Enter Reset OTP", font=FONT_HEADER, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(pady=12)
    otp_ent = Entry(otp_win, width=24, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    otp_ent.pack(pady=5)

    def verify():
        if otp_expired() or otp_ent.get().strip() != generated_otp:
            messagebox.showerror("Error", "Invalid or Expired OTP.", parent=otp_win)
            return
        clear_otp()
        otp_win.destroy()
        reset_password_window()

    Button(otp_win, text="Verify", command=verify, bg=COLOR_CARD_MINT, fg=COLOR_TEXT_BLACK, font=FONT_BTN).pack(pady=12)


def reset_password_window():
    rp_win = tk.Toplevel(main) if main else tk.Tk()
    rp_win.title("Enter New Password")
    rp_win.geometry("400x260")
    rp_win.config(bg=COLOR_BG_MAIN)

    Label(rp_win, text="Enter New Password", font=FONT_HEADER, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(pady=10)
    p1 = Entry(rp_win, show="*", width=28, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    p1.pack(pady=4)

    Label(rp_win, text="Confirm Password", font=FONT_HEADER, bg=COLOR_BG_MAIN, fg=COLOR_TEXT_BLACK).pack(pady=6)
    p2 = Entry(rp_win, show="*", width=28, font=FONT_BODY, fg=COLOR_TEXT_BLACK)
    p2.pack(pady=4)

    def do_update():
        if p1.get() != p2.get() or len(p1.get()) < 4:
            messagebox.showerror("Error", "Passwords must match and have at least 4 characters.", parent=rp_win)
            return
        user_update_password(forgot_username, hash_password(p1.get()))
        messagebox.showinfo("Success", "Password updated successfully in LMDB!", parent=rp_win)
        rp_win.destroy()

    Button(rp_win, text="Update Password", command=do_update, bg=COLOR_CARD_MINT, fg=COLOR_TEXT_BLACK, font=FONT_BTN).pack(pady=12)


# ==============================================================================
# MAIN GUI SCREENS & SELECTION MENUS
# ==============================================================================

def clear_root():
    if main is not None:
        for widget in main.winfo_children():
            widget.destroy()


def authenticate_role_switch(target_role):
    """Prompts for authentication before switching operational role."""
    auth_win = tk.Toplevel(main) if main else tk.Tk()
    auth_win.title("Role Transition Authentication")
    auth_win.geometry("500x380")
    auth_win.resizable(False, False)
    auth_win.config(bg=COLOR_BG_MAIN)
    auth_win.grab_set()

    hdr = Frame(auth_win, bg=COLOR_HEADER_BG, padx=12, pady=10, relief="groove", bd=2)
    hdr.pack(fill="x", padx=15, pady=(15, 10))

    target_name = "Administrator Console" if "Admin" in target_role else "QA Specialist Console"
    Label(
        hdr,
        text=f"Authentication Required: {target_name}",
        font=FONT_HEADER,
        bg=COLOR_HEADER_BG,
        fg=COLOR_TEXT_BLACK
    ).pack()

    Label(
        hdr,
        text=f"Target Role: {target_role}",
        font=("Arial", 9, "italic"),
        bg=COLOR_HEADER_BG,
        fg=COLOR_TEXT_BLACK
    ).pack(pady=(2, 0))

    form_frame = Frame(auth_win, bg="#FFFFFF", padx=20, pady=15, relief="ridge", bd=2)
    form_frame.pack(fill="both", expand=True, padx=15, pady=(0, 15))

    Label(form_frame, text="Username:", font=FONT_BTN, bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(4, 2))
    u_entry = Entry(form_frame, font=FONT_BODY, bg="#FAF9F6", fg=COLOR_TEXT_BLACK, width=32, bd=1, relief="solid")
    u_entry.pack(anchor="w", pady=(0, 8))
    u_entry.focus()

    Label(form_frame, text="Password:", font=FONT_BTN, bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(4, 2))
    p_entry = Entry(form_frame, show="*", font=FONT_BODY, bg="#FAF9F6", fg=COLOR_TEXT_BLACK, width=32, bd=1, relief="solid")
    p_entry.pack(anchor="w", pady=(0, 15))

    btn_row = Frame(form_frame, bg="#FFFFFF")
    btn_row.pack(fill="x", pady=(5, 0))

    def do_verify(event=None):
        u = u_entry.get().strip()
        p = p_entry.get().strip()

        if not u or not p:
            messagebox.showwarning("Notice", "Please enter both username and password.", parent=auth_win)
            return

        user = user_get(u)
        if not user or user.get("password") != hash_password(p):
            messagebox.showerror("Authentication Failed", "Invalid username or password.", parent=auth_win)
            return

        if user.get("role") != target_role:
            messagebox.showerror(
                "Unauthorized Role",
                f"User '{u}' is registered as '{user.get('role')}', which cannot access the {target_name}.",
                parent=auth_win
            )
            return

        messagebox.showinfo(
            "Access Granted",
            f"Authentication successful for {target_name}!\nWelcome, {user.get('full_name', u)}.",
            parent=auth_win
        )
        auth_win.destroy()

        if "Admin" in target_role:
            show_admin_dashboard()
        else:
            show_user_dashboard()

    p_entry.bind("<Return>", do_verify)
    u_entry.bind("<Return>", lambda e: p_entry.focus())

    Button(
        btn_row,
        text="  Verify & Switch Role  ",
        command=do_verify,
        font=FONT_BTN,
        bg=COLOR_CARD_MINT,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        padx=12,
        pady=5
    ).pack(side="left")

    Button(
        btn_row,
        text="  Cancel  ",
        command=auth_win.destroy,
        font=FONT_BODY,
        bg=COLOR_CARD_PEACH,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        padx=12,
        pady=5
    ).pack(side="right")


def setup_admin_menu_bar():
    """Setup top application cascading menu bar for Administrator."""
    if main is None:
        return
    menubar = Menu(main)

    menu_data = Menu(menubar, tearoff=0)
    menu_data.add_command(label="Load Ingredient Dataset...", command=upload_dataset)
    menu_data.add_command(label="Preprocess Textual Ingredients...", command=Preprocess_Dataset_button)
    menu_data.add_separator()
    menu_data.add_command(label="Launch Textual Ingredient EDA Explorer...", command=eda_nlp_analysis)
    menubar.add_cascade(label="Dataset & NLP", menu=menu_data)

    menu_feat = Menu(menubar, tearoff=0)
    menu_feat.add_command(label="SpanBERT Contextual Feature Extraction...", command=feature_extraction_button)
    menubar.add_cascade(label="SpanBERT Features", menu=menu_feat)

    menu_models = Menu(menubar, tearoff=0)
    menu_models.add_command(label="Train Decision Tree (DT)", command=existing_classifier1)
    menu_models.add_command(label="Train K-Nearest Neighbors (KNN)", command=existing_classifier2)
    menu_models.add_command(label="Train Gaussian Naive Bayes (GNB)", command=existing_classifier3)
    menubar.add_cascade(label="Baseline Models", menu=menu_models)

    menu_proposed = Menu(menubar, tearoff=0)
    menu_proposed.add_command(label="Train Contextual Rule Learning Classifier (CRLC.py)", command=final_classifier)
    menubar.add_cascade(label="Proposed CRLC Model", menu=menu_proposed)

    menu_analytics = Menu(menubar, tearoff=0)
    menu_analytics.add_command(label="Comparative Performance Table & Bar Chart", command=graph)
    menu_analytics.add_separator()
    menu_analytics.add_command(label="View Classifier Comparison Chart", command=lambda: show_saved_image("classifier_performance.png", "Classifier Comparison"))
    menu_analytics.add_command(label="View CRLC Confusion Matrix", command=lambda: show_saved_image("SpanBERT_CRLC_quality_confusion_matrix.png", "CRLC Confusion Matrix"))
    menu_analytics.add_command(label="View CRLC ROC Curve", command=lambda: show_saved_image("SpanBERT_CRLC_quality_roc_curve.png", "CRLC ROC Curve"))
    menubar.add_cascade(label="Analytics & Visuals", menu=menu_analytics)

    menu_session = Menu(menubar, tearoff=0)
    menu_session.add_command(label="Switch to QA Specialist Console", command=lambda: authenticate_role_switch(USER_ROLE))
    menu_session.add_command(label="Logout to Access Portal", command=show_login_screen)
    menu_session.add_separator()
    menu_session.add_command(label="Exit Application", command=main.destroy)
    menubar.add_cascade(label="Session", menu=menu_session)

    main.config(menu=menubar)


def setup_user_menu_bar():
    """Setup top application cascading menu bar for QA Specialist."""
    if main is None:
        return
    menubar = Menu(main)

    menu_qc = Menu(menubar, tearoff=0)
    menu_qc.add_command(label="Live Ingredient Safety & Regulatory Grading Console...", command=open_live_safety_grader)
    menu_qc.add_command(label="Batch Ingredient CSV Inspection & Export...", command=Prediction)
    menubar.add_cascade(label="Regulatory Safety Grading", menu=menu_qc)

    menu_sess = Menu(menubar, tearoff=0)
    menu_sess.add_command(label="Switch to Administrator Console", command=lambda: authenticate_role_switch(ADMIN_ROLE))
    menu_sess.add_command(label="Logout", command=show_login_screen)
    menu_sess.add_separator()
    menu_sess.add_command(label="Exit", command=main.destroy)
    menubar.add_cascade(label="Session", menu=menu_sess)

    main.config(menu=menubar)


def show_login_screen():
    if main is None:
        return
    clear_root()
    main.config(menu="")
    main.config(bg=COLOR_BG_MAIN)

    title_frame = Frame(main, bg=COLOR_HEADER_BG, bd=2, relief="groove")
    title_frame.pack(fill="x", padx=15, pady=(15, 20))

    Label(
        title_frame,
        text=PROJECT_TITLE,
        font=FONT_TITLE,
        bg=COLOR_HEADER_BG,
        fg=COLOR_TEXT_BLACK,
        pady=10
    ).pack()

    center_frame = Frame(main, bg="#FFFFFF", bd=2, relief="ridge")
    center_frame.pack(pady=20, padx=40, ipadx=25, ipady=25)

    Label(
        center_frame,
        text="Food Processing Supply Chain Regulatory Portal",
        font=("Arial", 14, "bold"),
        bg="#FFFFFF",
        fg=COLOR_TEXT_BLACK
    ).pack(pady=(10, 8))

    Label(
        center_frame,
        text="Select your operational role and access operation to proceed:",
        font=FONT_BODY,
        bg="#FFFFFF",
        fg=COLOR_TEXT_BLACK
    ).pack(pady=(0, 20))

    # Role Selector Menu
    Label(center_frame, text="Select Operational Role:", font=FONT_BTN, bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", padx=30, pady=(5, 2))
    role_var = tk.StringVar(value=ADMIN_ROLE)
    role_combo = ttk.Combobox(
        center_frame,
        textvariable=role_var,
        values=[ADMIN_ROLE, USER_ROLE],
        state="readonly",
        width=56,
        font=FONT_BODY
    )
    role_combo.pack(padx=30, pady=(2, 12))

    # Action Selector Menu
    Label(center_frame, text="Select Portal Operation:", font=FONT_BTN, bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", padx=30, pady=(5, 2))
    action_var = tk.StringVar(value="Secure Login Authentication")
    action_options = [
        "Secure Login Authentication",
        "Regulatory Onboarding Registration",
        "Reset Forgotten Password"
    ]
    action_combo = ttk.Combobox(
        center_frame,
        textvariable=action_var,
        values=action_options,
        state="readonly",
        width=56,
        font=FONT_BODY
    )
    action_combo.pack(padx=30, pady=(2, 20))

    def proceed_portal_action():
        selected_role = role_var.get()
        selected_action = action_var.get()

        if "Secure Login" in selected_action:
            login(selected_role)
        elif "Onboarding" in selected_action:
            signup(selected_role)
        elif "Reset" in selected_action:
            forgot_password()

    Button(
        center_frame,
        text="  Proceed with Selected Portal Operation  ",
        command=proceed_portal_action,
        font=FONT_BTN,
        bg=COLOR_CARD_MINT,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        padx=15,
        pady=7
    ).pack(pady=10)

    Label(
        main,
        text="Database: LMDB  |  Feature Extraction: SpanBERT  |  Target: quality  |  Classifiers: DT, KNN, GNB & Proposed CRLC",
        font=("Arial", 9, "bold"),
        bg=COLOR_BG_MAIN,
        fg=COLOR_TEXT_BLACK
    ).pack(side="bottom", pady=12)


def show_admin_dashboard():
    if main is None:
        return
    clear_root()
    global terminal_text

    main.config(bg=COLOR_BG_MAIN)
    setup_admin_menu_bar()

    title_frame = Frame(main, bg=COLOR_HEADER_BG, bd=2, relief="groove")
    title_frame.pack(fill="x", padx=10, pady=(10, 5))

    Label(
        title_frame,
        text=PROJECT_TITLE,
        font=FONT_TITLE,
        bg=COLOR_HEADER_BG,
        fg=COLOR_TEXT_BLACK,
        pady=6
    ).pack()

    # KPI Summary Cards Frame
    kpi_frame = Frame(main, bg=COLOR_BG_MAIN)
    kpi_frame.pack(fill="x", padx=10, pady=5)

    cards = [
        ("Feature Extraction", "SpanBERT Contextual Pooling", COLOR_CARD_LAVENDER),
        ("Target Column", "Regulatory 'quality' (High/Med/Low)", COLOR_CARD_MINT),
        ("Database", "LMDB Key-Value Storage", COLOR_CARD_AMBER),
        ("Proposed Logic", "CRLC Algorithm (CRLC.py)", COLOR_CARD_SKY),
    ]

    for title, val, col in cards:
        cf = Frame(kpi_frame, bg=col, bd=1, relief="ridge", padx=10, pady=6)
        cf.pack(side="left", fill="both", expand=True, padx=4)
        Label(cf, text=title, font=("Arial", 9, "bold"), bg=col, fg=COLOR_TEXT_BLACK).pack(anchor="w")
        Label(cf, text=val, font=("Arial", 10, "bold"), bg=col, fg=COLOR_TEXT_BLACK).pack(anchor="w")

    # Main Split View
    content_frame = Frame(main, bg=COLOR_BG_MAIN)
    content_frame.pack(fill="both", expand=True, padx=10, pady=5)

    ctrl_frame = Frame(content_frame, bg="#FFFFFF", bd=2, relief="ridge", padx=12, pady=12)
    ctrl_frame.pack(side="left", fill="y", padx=(0, 8))

    Label(ctrl_frame, text="REGULATORY CONTROL PANEL", font=FONT_BTN, bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(pady=(0, 8))

    # --- Section 1: Workflow Module Selector ---
    Label(ctrl_frame, text="Select Workflow Module:", font=("Arial", 9, "bold"), bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(4, 2))

    module_actions = [
        "Load Textual Ingredient Dataset",
        "Preprocess Textual Ingredients",
        "Textual Ingredient EDA Graph Explorer",
        "SpanBERT Contextual Feature Extraction",
        "Train Decision Tree (DT)",
        "Train K-Nearest Neighbors (KNN)",
        "Train Gaussian Naive Bayes (GNB)",
        "Train Proposed CRLC Algorithm (CRLC.py)",
        "Comparative Performance Table & Graphs",
        "Logout to Regulatory Portal"
    ]

    module_func_map = {
        module_actions[0]: upload_dataset,
        module_actions[1]: Preprocess_Dataset_button,
        module_actions[2]: eda_nlp_analysis,
        module_actions[3]: feature_extraction_button,
        module_actions[4]: existing_classifier1,
        module_actions[5]: existing_classifier2,
        module_actions[6]: existing_classifier3,
        module_actions[7]: final_classifier,
        module_actions[8]: graph,
        module_actions[9]: show_login_screen
    }

    module_var = tk.StringVar(value=module_actions[0])
    module_combo = ttk.Combobox(
        ctrl_frame,
        textvariable=module_var,
        values=module_actions,
        state="readonly",
        width=38,
        font=FONT_BODY
    )
    module_combo.pack(pady=4)

    def execute_selected_module():
        selected = module_var.get()
        fn = module_func_map.get(selected)
        if fn:
            fn()

    Button(
        ctrl_frame,
        text="▶  Execute Selected Module  ",
        command=execute_selected_module,
        font=FONT_BTN,
        bg=COLOR_CARD_MINT,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        width=32,
        pady=5
    ).pack(pady=(4, 12))

    # --- Section 2: Visualization Selector ---
    Label(ctrl_frame, text="Select Performance Visualization:", font=("Arial", 9, "bold"), bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(6, 2))

    vis_options = [
        "Overall Classifier Comparison Bar Chart",
        "Regulatory Grade [High] Performance Chart",
        "Regulatory Grade [Medium] Performance Chart",
        "Regulatory Grade [Low] Performance Chart",
        "CRLC Confusion Matrix Heatmap",
        "CRLC ROC Curve (One-vs-Rest)",
        "DT Confusion Matrix Heatmap",
        "DT ROC Curve (One-vs-Rest)",
        "KNN Confusion Matrix Heatmap",
        "KNN ROC Curve (One-vs-Rest)",
        "GNB Confusion Matrix Heatmap",
        "GNB ROC Curve (One-vs-Rest)"
    ]

    vis_file_map = {
        vis_options[0]: ("classifier_performance.png", "Overall Classifier Comparison"),
        vis_options[1]: ("class_High_performance.png", "High Quality Grade Performance"),
        vis_options[2]: ("class_Medium_performance.png", "Medium Quality Grade Performance"),
        vis_options[3]: ("class_Low_performance.png", "Low Quality Grade Performance"),
        vis_options[4]: ("SpanBERT_CRLC_quality_confusion_matrix.png", "CRLC Confusion Matrix"),
        vis_options[5]: ("SpanBERT_CRLC_quality_roc_curve.png", "CRLC ROC Curves"),
        vis_options[6]: ("SpanBERT_DT_quality_confusion_matrix.png", "Decision Tree Confusion Matrix"),
        vis_options[7]: ("SpanBERT_DT_quality_roc_curve.png", "Decision Tree ROC Curves"),
        vis_options[8]: ("SpanBERT_KNN_quality_confusion_matrix.png", "KNN Confusion Matrix"),
        vis_options[9]: ("SpanBERT_KNN_quality_roc_curve.png", "KNN ROC Curves"),
        vis_options[10]: ("SpanBERT_GNB_quality_confusion_matrix.png", "GNB Confusion Matrix"),
        vis_options[11]: ("SpanBERT_GNB_quality_roc_curve.png", "GNB ROC Curves")
    }

    vis_var = tk.StringVar(value=vis_options[0])
    vis_combo = ttk.Combobox(
        ctrl_frame,
        textvariable=vis_var,
        values=vis_options,
        state="readonly",
        width=38,
        font=FONT_BODY
    )
    vis_combo.pack(pady=4)

    def display_selected_visualization():
        sel = vis_var.get()
        if sel in vis_file_map:
            fn, title = vis_file_map[sel]
            show_saved_image(fn, title)

    Button(
        ctrl_frame,
        text="📊  View Selected Visualization  ",
        command=display_selected_visualization,
        font=FONT_BTN,
        bg=COLOR_CARD_SKY,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        width=32,
        pady=5
    ).pack(pady=(4, 12))

    # --- Section 3: EDA & Quick Navigation Actions ---
    Label(ctrl_frame, text="Interactive Exploratory Actions:", font=("Arial", 9, "bold"), bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(6, 2))

    Button(
        ctrl_frame,
        text="📈  Open EDA Ingredient Graph Explorer  ",
        command=eda_nlp_analysis,
        font=FONT_BTN,
        bg=COLOR_CARD_AMBER,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        width=32,
        pady=5
    ).pack(pady=(4, 12))

    Label(ctrl_frame, text="Quick Console Actions:", font=("Arial", 9, "bold"), bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(6, 2))

    nav_options = [
        "Switch to QA Specialist Console",
        "Clear Terminal Console Log",
        "Logout to Access Portal"
    ]
    nav_var = tk.StringVar(value=nav_options[0])
    nav_combo = ttk.Combobox(
        ctrl_frame,
        textvariable=nav_var,
        values=nav_options,
        state="readonly",
        width=38,
        font=FONT_BODY
    )
    nav_combo.pack(pady=4)

    def execute_nav_action():
        choice = nav_var.get()
        if "QA Specialist" in choice:
            authenticate_role_switch(USER_ROLE)
        elif "Clear" in choice:
            terminal_text.delete('1.0', END)
        elif "Logout" in choice:
            show_login_screen()

    Button(
        ctrl_frame,
        text="⚡  Run Selected Quick Action  ",
        command=execute_nav_action,
        font=FONT_BTN,
        bg=COLOR_CARD_LAVENDER,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        width=32,
        pady=5
    ).pack(pady=(4, 8))

    # Right Terminal Console
    right_frame = Frame(content_frame, bg="#FFFFFF", bd=2, relief="ridge")
    right_frame.pack(side="right", fill="both", expand=True)

    header_bar = Frame(right_frame, bg=COLOR_CARD_SKY, padx=8, pady=4)
    header_bar.pack(fill="x")
    Label(header_bar, text="Interactive Execution Terminal & Regulatory Progress Monitor", font=FONT_BTN, bg=COLOR_CARD_SKY, fg=COLOR_TEXT_BLACK).pack(side="left")

    terminal_text = Text(right_frame, wrap="word", bg="#FAF9F6", fg=COLOR_TEXT_BLACK, font=FONT_CONSOLE)
    scrollbar = Scrollbar(right_frame, command=terminal_text.yview)
    terminal_text.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    terminal_text.pack(side="left", fill="both", expand=True, padx=5, pady=5)

    log_terminal(f"=== {PROJECT_TITLE} ===\n")
    log_terminal(f"Active Role: {ADMIN_ROLE}\n")
    log_terminal("Database: LMDB Key-Value Storage | Feature Extraction: SpanBERT\n")
    log_terminal("Models: Decision Tree (DT), K-Nearest Neighbors (KNN), Gaussian Naive Bayes (GNB), Proposed CRLC\n")
    log_terminal("Select any workflow module or visualization from the control selectors to proceed.\n\n")


def show_user_dashboard():
    if main is None:
        return
    clear_root()
    global terminal_text

    main.config(bg=COLOR_BG_MAIN)
    setup_user_menu_bar()

    title_frame = Frame(main, bg=COLOR_HEADER_BG, bd=2, relief="groove")
    title_frame.pack(fill="x", padx=10, pady=(10, 5))

    Label(
        title_frame,
        text=PROJECT_TITLE,
        font=FONT_TITLE,
        bg=COLOR_HEADER_BG,
        fg=COLOR_TEXT_BLACK,
        pady=6
    ).pack()

    u_bar = Frame(main, bg=COLOR_CARD_SKY, padx=10, pady=5)
    u_bar.pack(fill="x", padx=10, pady=4)
    Label(u_bar, text=f"Active Console: {USER_ROLE}", font=FONT_HEADER, bg=COLOR_CARD_SKY, fg=COLOR_TEXT_BLACK).pack(side="left")
    Button(u_bar, text="  Logout  ", command=show_login_screen, bg=COLOR_CARD_CORAL, fg=COLOR_TEXT_BLACK, font=FONT_BTN).pack(side="right")

    content_frame = Frame(main, bg=COLOR_BG_MAIN)
    content_frame.pack(fill="both", expand=True, padx=10, pady=5)

    ctrl_frame = Frame(content_frame, bg="#FFFFFF", bd=2, relief="ridge", padx=12, pady=15)
    ctrl_frame.pack(side="left", fill="y", padx=(0, 8))

    Label(ctrl_frame, text="REGULATORY INSPECTION CONTROLS", font=FONT_BTN, bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(pady=(0, 10))

    Label(ctrl_frame, text="Select Inspection Operation:", font=("Arial", 9, "bold"), bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(4, 2))

    qc_actions = [
        "Live Ingredient Safety & Regulatory Grading Console",
        "Batch Ingredient CSV Inspection & Export",
        "Clear Terminal Console Log"
    ]
    qc_action_var = tk.StringVar(value=qc_actions[0])
    qc_combo = ttk.Combobox(
        ctrl_frame,
        textvariable=qc_action_var,
        values=qc_actions,
        state="readonly",
        width=40,
        font=FONT_BODY
    )
    qc_combo.pack(pady=4)

    def execute_qc_action():
        act = qc_action_var.get()
        if "Live Ingredient" in act:
            open_live_safety_grader()
        elif "Batch Ingredient" in act:
            Prediction()
        elif "Clear Terminal" in act:
            terminal_text.delete('1.0', END)

    Button(
        ctrl_frame,
        text="▶  Execute Selected Operation  ",
        command=execute_qc_action,
        font=FONT_BTN,
        bg=COLOR_CARD_MINT,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        width=32,
        pady=5
    ).pack(pady=(4, 15))

    Label(ctrl_frame, text="Inspect Safety Protocol Policy:", font=("Arial", 9, "bold"), bg="#FFFFFF", fg=COLOR_TEXT_BLACK).pack(anchor="w", pady=(6, 2))

    policy_options = [
        "Grade A - Approved: Full Supply Chain Ingestion",
        "Grade B - Conditional: Secondary Laboratory Titration",
        "Grade C - Non-Compliant: Immediate Biosecurity Quarantine"
    ]
    policy_var = tk.StringVar(value=policy_options[0])
    policy_combo = ttk.Combobox(
        ctrl_frame,
        textvariable=policy_var,
        values=policy_options,
        state="readonly",
        width=40,
        font=FONT_BODY
    )
    policy_combo.pack(pady=4)

    def inspect_policy():
        sel = policy_var.get()
        log_terminal("\n======================================================================\n")
        log_terminal(f"  REGULATORY PROTOCOL DETAILS: {sel}\n")
        log_terminal("======================================================================\n")
        if "Grade A" in sel:
            log_terminal("Standard Action: Immediate clearance granted for primary processing and distribution.\n")
            log_terminal("Requirements   : Standard microbial count within limits, sensory profile intact.\n\n")
        elif "Grade B" in sel:
            log_terminal("Standard Action: Hold batch in holding tank. Execute secondary laboratory titration.\n")
            log_terminal("Requirements   : Requires secondary supervisor approval before batch blending.\n\n")
        else:
            log_terminal("Standard Action: Immediate supply chain quarantine. Tag container seals.\n")
            log_terminal("Requirements   : Biosecurity inspection report and disposal protocol initiated.\n\n")

    Button(
        ctrl_frame,
        text="ℹ️  View Safety Protocol & Policy  ",
        command=inspect_policy,
        font=FONT_BTN,
        bg=COLOR_CARD_SKY,
        fg=COLOR_TEXT_BLACK,
        relief="raised",
        width=32,
        pady=5
    ).pack(pady=(4, 15))

    Button(
        ctrl_frame,
        text="Switch to Administrator Console",
        command=lambda: authenticate_role_switch(ADMIN_ROLE),
        font=FONT_BTN,
        bg=COLOR_CARD_LAVENDER,
        fg=COLOR_TEXT_BLACK,
        width=32,
        pady=4
    ).pack(side="bottom", pady=10)

    right_frame = Frame(content_frame, bg="#FFFFFF", bd=2, relief="ridge")
    right_frame.pack(side="right", fill="both", expand=True)

    header_bar = Frame(right_frame, bg=COLOR_CARD_MINT, padx=8, pady=4)
    header_bar.pack(fill="x")
    Label(header_bar, text="Regulatory Inspection & Safety Grading Output Log", font=FONT_BTN, bg=COLOR_CARD_MINT, fg=COLOR_TEXT_BLACK).pack(side="left")

    terminal_text = Text(right_frame, wrap="word", bg="#FAF9F6", fg=COLOR_TEXT_BLACK, font=FONT_CONSOLE)
    scrollbar = Scrollbar(right_frame, command=terminal_text.yview)
    terminal_text.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    terminal_text.pack(side="left", fill="both", expand=True, padx=5, pady=5)

    log_terminal("Welcome to the Quality Assurance & Ingredient Safety Specialist Console.\n")
    log_terminal("Use the operational selectors on the left or top menu to launch live single ingredient evaluation or batch CSV inspection.\n\n")


# ==============================================================================
# MAIN APPLICATION ENTRY POINT
# ==============================================================================

main = None


def run_gui():
    global main
    main = tk.Tk()
    main.title(PROJECT_TITLE)

    screen_width = main.winfo_screenwidth()
    screen_height = main.winfo_screenheight()
    main.geometry(f"{screen_width}x{screen_height}")
    main.config(bg=COLOR_BG_MAIN)

    show_login_screen()
    main.mainloop()


if __name__ == '__main__':
    run_gui()
