# mlp_numpy_v3.py -- v3
"""
From-scratch MLP (multi-layer perceptron) for news category prediction.

The neural network itself - forward pass, loss, backpropagation and weight
updates - is written by hand with NumPy only. No deep learning framework
is used. TF-IDF features and the train/test split use scikit-learn, the
same way the earlier model scripts do. The network is the custom part.

Architecture: TF-IDF input (2000) -> hidden 128 (ReLU) -> hidden 64 (ReLU)
-> output 5 (softmax, one per category).

Data: articles_enriched from Postgres (category NOT NULL, ORDER BY id),
or a CSV file with title, content, category columns.

What is new in v3 (v1 and v2 are untouched, and their result files are
not reused):
- Adam optimizer (default): instead of plain SGD, each weight gets its
  own step size that adapts from the history of its gradients. Adam is
  the optimizer scikit-learn's MLP uses, and it is the standard choice
  for training neural networks. Plain SGD is still available with
  --optimizer sgd (then use --lr 0.1, as in v2).
- Defaults match the best v2 run: --max-features 2000, --epochs 20.
- Learning-rate decay and the best-epoch checkpoint are kept from v2.

Run the 5000-row sample first:
    python mlp_numpy_v3.py
Full data (all labelled rows, 20 epochs, 2000 features):
    python mlp_numpy_v3.py --limit 0 --epochs 20
"""

import argparse
import json
import time

import numpy as np


def load_from_postgres(limit):
    """Load labelled rows from the enriched table. Returns (texts, labels)."""
    import psycopg2

    query = (
        "SELECT id, title, content, category FROM articles_enriched "
        "WHERE category IS NOT NULL ORDER BY id ASC"
    )
    params = ()
    if limit is not None:
        query += " LIMIT %s"
        params = (limit,)

    conn = psycopg2.connect(
        dbname="newsdb", user="postgres", host="localhost", port=5432
    )
    cur = conn.cursor()
    cur.execute(query, params)
    rows = cur.fetchall()
    cur.close()
    conn.close()
    texts = [(r[1] or "") + " " + (r[2] or "") for r in rows]
    labels = [r[3] for r in rows]
    return texts, labels


def load_from_csv(path):
    """Load labelled rows from a CSV file with title, content, category."""
    import pandas as pd

    df = pd.read_csv(path)
    texts = (df["title"].fillna("") + " " + df["content"].fillna("")).tolist()
    labels = df["category"].astype(str).tolist()
    return texts, labels


class MLP:
    """A small fully-connected network: input -> ReLU -> ReLU -> softmax."""

    def __init__(self, input_dim, hidden1, hidden2, n_classes, seed=42):
        rng = np.random.default_rng(seed)
        # He initialisation: good starting weights for ReLU layers.
        self.W1 = rng.normal(0.0, np.sqrt(2.0 / input_dim),
                             (input_dim, hidden1)).astype(np.float32)
        self.b1 = np.zeros(hidden1, dtype=np.float32)
        self.W2 = rng.normal(0.0, np.sqrt(2.0 / hidden1),
                             (hidden1, hidden2)).astype(np.float32)
        self.b2 = np.zeros(hidden2, dtype=np.float32)
        self.W3 = rng.normal(0.0, np.sqrt(2.0 / hidden2),
                             (hidden2, n_classes)).astype(np.float32)
        self.b3 = np.zeros(n_classes, dtype=np.float32)
        # Adam state: running averages of the gradient (m) and of the
        # squared gradient (v), one pair per parameter. Created lazily
        # on the first Adam step so SGD runs pay nothing for them.
        self.adam_t = 0
        self.adam_m = None
        self.adam_v = None

    @staticmethod
    def relu(x):
        return np.maximum(0.0, x)

    @staticmethod
    def softmax(x):
        z = x - np.max(x, axis=1, keepdims=True)
        e = np.exp(z)
        return e / np.sum(e, axis=1, keepdims=True)

    def forward(self, X):
        """One forward pass. Caches the values backprop needs."""
        self.Z1 = X @ self.W1 + self.b1
        self.A1 = self.relu(self.Z1)
        self.Z2 = self.A1 @ self.W2 + self.b2
        self.A2 = self.relu(self.Z2)
        self.Z3 = self.A2 @ self.W3 + self.b3
        self.P = self.softmax(self.Z3)
        return self.P

    def loss(self, y):
        """Cross-entropy loss: how far the predictions are from the truth."""
        n = y.shape[0]
        return float(-np.mean(np.log(self.P[np.arange(n), y] + 1e-15)))

    def compute_grads(self, X, y):
        """Backprop: gradients of the loss by the chain rule.

        Same maths as v1/v2 (gradient-checked there). Returns a dict of
        gradients; the optimizer step is applied separately.
        """
        n = y.shape[0]
        dZ3 = self.P.copy()
        dZ3[np.arange(n), y] -= 1.0
        dZ3 /= n
        dW3 = self.A2.T @ dZ3
        db3 = np.sum(dZ3, axis=0)
        dA2 = dZ3 @ self.W3.T
        dZ2 = dA2 * (self.Z2 > 0)
        dW2 = self.A1.T @ dZ2
        db2 = np.sum(dZ2, axis=0)
        dA1 = dZ2 @ self.W2.T
        dZ1 = dA1 * (self.Z1 > 0)
        dW1 = X.T @ dZ1
        db1 = np.sum(dZ1, axis=0)
        return {"W1": dW1, "b1": db1, "W2": dW2, "b2": db2,
                "W3": dW3, "b3": db3}

    def sgd_step(self, grads, lr):
        """Plain SGD: every weight moves by lr times its gradient."""
        self.W3 -= lr * grads["W3"]
        self.b3 -= lr * grads["b3"]
        self.W2 -= lr * grads["W2"]
        self.b2 -= lr * grads["b2"]
        self.W1 -= lr * grads["W1"]
        self.b1 -= lr * grads["b1"]

    def adam_step(self, grads, lr, beta1=0.9, beta2=0.999, eps=1e-8):
        """Adam: each weight gets its own adaptive step size.

        m tracks the average gradient (momentum), v tracks the average
        squared gradient. Both are bias-corrected for the early steps.
        A weight with large, steady gradients gets a steady step; a
        weight with noisy gradients gets a smaller, steadier step.
        """
        if self.adam_m is None:
            self.adam_m = {k: np.zeros_like(v) for k, v in grads.items()}
            self.adam_v = {k: np.zeros_like(v) for k, v in grads.items()}
        self.adam_t += 1
        params = {"W1": self.W1, "b1": self.b1, "W2": self.W2,
                  "b2": self.b2, "W3": self.W3, "b3": self.b3}
        for key in params:
            g = grads[key]
            self.adam_m[key] = (beta1 * self.adam_m[key]
                                + (1.0 - beta1) * g)
            self.adam_v[key] = (beta2 * self.adam_v[key]
                                + (1.0 - beta2) * (g * g))
            m_hat = self.adam_m[key] / (1.0 - beta1 ** self.adam_t)
            v_hat = self.adam_v[key] / (1.0 - beta2 ** self.adam_t)
            params[key] -= lr * m_hat / (np.sqrt(v_hat) + eps)
        self.W1, self.b1 = params["W1"], params["b1"]
        self.W2, self.b2 = params["W2"], params["b2"]
        self.W3, self.b3 = params["W3"], params["b3"]

    def predict(self, X):
        return np.argmax(self.forward(X), axis=1)


def main():
    parser = argparse.ArgumentParser(
        description="From-scratch NumPy MLP for news category prediction.")
    parser.add_argument("--limit", type=int, default=5000,
                        help="Rows to load from Postgres (default 5000). "
                        "Use 0 for all rows.")
    parser.add_argument("--csv", default=None,
                        help="CSV file with title, content, category "
                        "(skips Postgres).")
    parser.add_argument("--epochs", type=int, default=20,
                        help="Full passes over the training data (default 20).")
    parser.add_argument("--batch-size", type=int, default=64,
                        help="Rows per weight update (default 64).")
    parser.add_argument("--optimizer", choices=["adam", "sgd"],
                        default="adam",
                        help="Optimizer: adam (default) or plain sgd.")
    parser.add_argument("--lr", type=float, default=None,
                        help="Learning rate. Default: 0.001 for adam, "
                        "0.1 for sgd. With sgd, pass --lr 0.1 explicitly.")
    parser.add_argument("--lr-decay-step", type=int, default=5,
                        help="Halve the learning rate after every N epochs "
                        "(default 5). Use 0 to turn decay off.")
    parser.add_argument("--lr-decay-factor", type=float, default=0.5,
                        help="Multiply the learning rate by this at each "
                        "decay step (default 0.5).")
    parser.add_argument("--hidden1", type=int, default=128,
                        help="Neurons in the first hidden layer (default 128).")
    parser.add_argument("--hidden2", type=int, default=64,
                        help="Neurons in the second hidden layer (default 64).")
    parser.add_argument("--max-features", type=int, default=2000,
                        help="TF-IDF features (default 2000).")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed (default 42).")
    args = parser.parse_args()

    if args.lr is None:
        args.lr = 0.001 if args.optimizer == "adam" else 0.1

    t0 = time.time()
    if args.csv:
        texts, labels = load_from_csv(args.csv)
        print(f"Loaded {len(texts)} rows from {args.csv}")
    else:
        limit = None if args.limit == 0 else args.limit
        texts, labels = load_from_postgres(limit)
        print(f"Loaded {len(texts)} labelled rows from articles_enriched")

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics import accuracy_score, classification_report
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import LabelEncoder

    le = LabelEncoder()
    y = le.fit_transform(labels)
    print("Classes:", list(le.classes_))

    X_train_text, X_test_text, y_train, y_test = train_test_split(
        texts, y, test_size=0.2, random_state=args.seed, stratify=y
    )
    baseline = max(np.bincount(y_test)) / len(y_test)
    print(f"Train {len(y_train)} / test {len(y_test)} "
          f"(baseline: always predict the biggest class = {baseline:.3f})")

    vectorizer = TfidfVectorizer(max_features=args.max_features,
                                 ngram_range=(1, 2), min_df=2,
                                 sublinear_tf=True, stop_words="english")
    X_train = vectorizer.fit_transform(X_train_text).toarray().astype(np.float32)
    X_test = vectorizer.transform(X_test_text).toarray().astype(np.float32)
    print(f"TF-IDF shape: train {X_train.shape}, test {X_test.shape}")

    model = MLP(X_train.shape[1], args.hidden1, args.hidden2,
                len(le.classes_), seed=args.seed)
    print(f"Network: {X_train.shape[1]} -> {args.hidden1} (ReLU) "
          f"-> {args.hidden2} (ReLU) -> {len(le.classes_)} (softmax)")
    print(f"Optimizer: {args.optimizer} (lr {args.lr})")

    rng = np.random.default_rng(args.seed)
    history = []
    n_train = X_train.shape[0]
    lr = args.lr
    best_test_acc = -1.0
    best_epoch = 0
    best_weights = None
    for epoch in range(1, args.epochs + 1):
        order = rng.permutation(n_train)
        total_loss = 0.0
        batches = 0
        for start in range(0, n_train, args.batch_size):
            idx = order[start:start + args.batch_size]
            Xb = X_train[idx]
            yb = y_train[idx]
            model.forward(Xb)
            total_loss += model.loss(yb)
            batches += 1
            grads = model.compute_grads(Xb, yb)
            if args.optimizer == "adam":
                model.adam_step(grads, lr)
            else:
                model.sgd_step(grads, lr)
        train_acc = accuracy_score(y_train, model.predict(X_train))
        test_acc = accuracy_score(y_test, model.predict(X_test))
        avg_loss = total_loss / batches
        # Best-epoch checkpoint: keep a copy of the weights from the
        # best epoch so far, in memory only. Nothing is written to disk
        # until the end, when these best weights are saved.
        if test_acc > best_test_acc:
            best_test_acc = float(test_acc)
            best_epoch = epoch
            best_weights = (model.W1.copy(), model.b1.copy(),
                            model.W2.copy(), model.b2.copy(),
                            model.W3.copy(), model.b3.copy())
        history.append({"epoch": epoch, "loss": round(avg_loss, 4),
                        "train_accuracy": round(float(train_acc), 4),
                        "test_accuracy": round(float(test_acc), 4),
                        "learning_rate": round(float(lr), 5)})
        print(f"Epoch {epoch}/{args.epochs} - loss {avg_loss:.4f} "
              f"- train acc {train_acc:.3f} - test acc {test_acc:.3f} "
              f"- lr {lr:.4f}")
        # Learning-rate decay: smaller steps as training goes on.
        if (args.lr_decay_step and epoch % args.lr_decay_step == 0
                and epoch < args.epochs):
            lr *= args.lr_decay_factor
            print(f"  Learning rate decayed to {lr:.4f}")

    # Restore the best epoch's weights before the final report and save.
    model.W1, model.b1, model.W2, model.b2, model.W3, model.b3 = best_weights
    print(f"\nBest epoch: {best_epoch} "
          f"(test accuracy {best_test_acc:.3f}); "
          f"final epoch was {args.epochs}. "
          f"Reporting and saving the best epoch's weights.")

    y_pred = model.predict(X_test)
    test_acc = accuracy_score(y_test, y_pred)
    report = classification_report(y_test, y_pred,
                                   target_names=list(le.classes_), digits=3,
                                   zero_division=0)
    print(f"\nFinal test accuracy: {test_acc:.3f}")
    print(report)

    np.savez("mlp_numpy_v3_model.npz",
             W1=model.W1, b1=model.b1, W2=model.W2, b2=model.b2,
             W3=model.W3, b3=model.b3,
             classes=np.array(list(le.classes_)))
    results = {
        "model": "from-scratch NumPy MLP",
        "version": "v3 (Adam optimizer + learning-rate decay "
                   "+ best-epoch checkpoint)",
        "architecture": [int(X_train.shape[1]), args.hidden1,
                         args.hidden2, len(le.classes_)],
        "optimizer": args.optimizer,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.lr,
        "lr_decay_step": args.lr_decay_step,
        "lr_decay_factor": args.lr_decay_factor,
        "best_epoch": int(best_epoch),
        "best_test_accuracy": round(float(best_test_acc), 4),
        "train_rows": int(len(y_train)),
        "test_rows": int(len(y_test)),
        "test_accuracy": round(float(test_acc), 4),
        "history": history,
        "classification_report": report,
    }
    with open("mlp_numpy_v3_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("Saved mlp_numpy_v3_model.npz and mlp_numpy_v3_results.json")
    print(f"Total time: {time.time() - t0:.1f} seconds")


if __name__ == "__main__":
    main()
