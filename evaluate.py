"""Reproducible comparison on hand-authored aliases, independent of OCR."""
import sys
import numpy as np
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression
from fields import SEED, pipeline

if __name__ == '__main__':
    x, y = list(SEED), list(SEED.values())
    folds = StratifiedKFold(4, shuffle=True, random_state=42)
    models = [LogisticRegression(C=8, max_iter=500), SVC(kernel='linear'),
              RandomForestClassifier(n_estimators=150, random_state=42)]
    for model in models:
        name = type(model).__name__
        pred = cross_val_predict(pipeline(model), x, y, cv=folds)
        scores = dict(accuracy=accuracy_score(y, pred), macro_f1=f1_score(y, pred, average='macro'))
        print(name, {k: round(v, 3) for k, v in scores.items()})
        print(np.unique(y), confusion_matrix(y, pred), sep='\n')
        if '--track' in sys.argv:
            import mlflow
            with mlflow.start_run(run_name=name):
                mlflow.log_params({'folds': 4, 'examples': len(x), 'seed': 42})
                mlflow.log_metrics(scores)
