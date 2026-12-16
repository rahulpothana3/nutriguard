# NutriGuard

**An Intelligent Food Safety Analysis and Regulatory Grading System**

NutriGuard is a Flask-based web application designed for textual ingredient quality grading and food safety analysis. It combines Machine Learning and Natural Language Processing (NLP) to analyze food ingredient descriptions, extract meaningful information, and evaluate food quality using structured grading methodologies.

## Key Features

- **Ingredient Analysis:** Analyze textual food ingredient descriptions.
- **Machine Learning:** Apply multiple classification algorithms for quality prediction.
- **NLP Processing:** Text preprocessing, tokenization, stop-word removal, and lemmatization.
- **Contextual Feature Extraction:** SpanBERT-based contextual representations.
- **Food Quality Grading:** Classify food quality using a proposed Contextual Rule Learning Classifier.
- **User Authentication:** Separate user and administrator functionality.
- **Prediction History:** Maintain user prediction records.
- **Model Evaluation:** Accuracy, precision, recall, F1-score, confusion matrices, and ROC curves where supported.

## Machine Learning Workflow

1. **Dataset:** Upload a CSV containing a text description column and a `quality` target column.
2. **Preprocessing:** Lowercase conversion, regex tokenization, English stop-word filtering, and WordNet lemmatization.
3. **Feature Extraction:** SpanBERT contextual representations using CLS, mean-span, and max-span pooling, projected to 256 dimensions.
4. **Class Balancing:** SMOTE or RandomOverSampler, depending on class availability.
5. **Model Training:** Decision Tree, K-Nearest Neighbors, Gaussian Naive Bayes, and Contextual Rule Learning Classifier.
6. **Evaluation:** Accuracy, macro precision, macro recall, macro F1, confusion matrices, and ROC curves when probabilities are available.
7. **Prediction:** Single and batch predictions using the proposed classifier and the same feature extraction pipeline.

## Technologies Used

- Python
- Flask
- HTML
- CSS
- JavaScript
- Machine Learning
- Natural Language Processing (NLP)
- SpanBERT
- SQLite / LMDB (as configured in the application)

## Project Structure

```text
NutriGuard/
├── admin/
├── authentication/
├── backend/
│   ├── app.py
│   ├── create_admin.py
│   └── ml_pipeline.py
├── css/
├── data/
├── js/
├── ml_original/
├── user/
├── index.html
├── requirements.txt
└── README.md
```

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/rahulpothana3/nutriguard.git
cd nutriguard
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate the environment (Windows)

```powershell
.venv\Scripts\activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Start the application

```bash
python backend/create_admin.py
python backend/app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000
```

## Security Notes

- Never upload API keys, passwords, or secret environment files.
- Do not commit private user databases or personal information.
- Configure a secure Flask secret key before deployment.
- Keep sensitive datasets and private model resources out of public repositories.

## Author

**Pothana Rahul**

GitHub: [@rahulpothana3](https://github.com/rahulpothana3)

---

*NutriGuard – Supporting safer and more transparent food processing supply chains.*
