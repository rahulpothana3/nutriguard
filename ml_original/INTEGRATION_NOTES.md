# Original ML source integration

The files in this directory were copied from the supplied backend archive. The web application imports `XAI_Prediction` for the original preprocessing, food-relevance gate, SpanBERT feature extraction and grading metadata, then loads `model/SpanBERT_quality_CRLC_model.pkl` and `model/labels_quality.npy` directly for inference. It deliberately does not call the legacy GUI prediction helper because that helper includes benchmark-string overrides and heuristic fallback behavior. The web inference path fails closed if the supplied trained artifacts or required runtime dependencies are unavailable.

The supplied DT, GNB and KNN models, feature matrix, projection, datasets, plots and LMDB store are preserved alongside the CRLC model.
