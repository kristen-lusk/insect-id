"""
Model loading and prediction with no Streamlit dependency, shared by the web app,
the benchmark script and (later) a mobile-app API.

The Identifier loads the model once. The label set can then be switched per request
(everywhere / one region) without reloading anything.
"""
import threading

import numpy as np
from bioclip import Rank, TreeOfLifeClassifier

from region import describe, region_mask


class Identifier:
    def __init__(self, model="v2", insects_only=True):
        if model == "v1":
            try:
                from bioclip import BIOCLIP_V1_MODEL_STR
            except ImportError:
                raise RuntimeError("Old pybioclip installed. Run: pip install -U pybioclip")
            clf = TreeOfLifeClassifier(model_str=BIOCLIP_V1_MODEL_STR)
        else:
            clf = TreeOfLifeClassifier()  # BioCLIP 2 by default in current pybioclip
        self.clf = clf

        # One row per label, in the same order as the model's text embeddings.
        self.df = clf.get_label_data()
        self.class_col = Rank.CLASS.get_label()
        self.order_col = Rank.ORDER.get_label()
        self.species_col = Rank.SPECIES.get_label()
        self.genus_col = Rank.GENUS.get_label()
        self.family_col = Rank.FAMILY.get_label()

        self.base_mask = None  # None = every label
        if insects_only:
            base = (self.df[self.class_col] == "Insecta").to_numpy()
            if not base.any():
                raise RuntimeError("No insect labels were found in the model's label data.")
            self.base_mask = base

        # The classifier object is shared between visitors, so scope changes and
        # predictions happen under a lock.
        self._lock = threading.Lock()
        self._applied_key = object()      # sentinel: nothing applied yet
        self._applied_info = None

    # ------------------------------------------------------------------
    def _set_subset(self, mask):
        """
        Restrict the classifier to labels where mask is True (None/all-True = no restriction).

        pybioclip's own apply_filter() does the same thing with a slow Python loop over
        every label. It only stores two attributes, so we set them directly using
        vectorized indexing, which makes switching region take about a second.
        """
        clf = self.clf
        if mask is None or mask.all():
            clf._subset_txt_embeddings = None
            clf._subset_txt_names = None
            return
        idx = np.flatnonzero(mask)
        try:
            import torch
            index = torch.as_tensor(idx)
        except ImportError:
            index = idx
        clf._subset_txt_embeddings = clf.txt_embeddings[:, index]
        clf._subset_txt_names = [clf.txt_names[i] for i in idx]
        # Safety net: if a future pybioclip stores the subset differently, fall back to
        # the library's own (slower) method rather than silently ignoring the region.
        getter = getattr(clf, "get_txt_embeddings", None)
        if getter is not None and getter().shape[1] != len(idx):
            clf.apply_filter(mask.tolist())

    def _apply(self, tokens, key):
        if key == self._applied_key:
            return self._applied_info
        if tokens:
            rmask = region_mask(self.df, tokens, self.genus_col, self.family_col)
            mask = rmask if self.base_mask is None else (self.base_mask & rmask)
            if not mask.any():
                raise ValueError(
                    "That region list matched none of the model's insect labels. "
                    "Check that it contains scientific names (genus or species).")
            note = describe(self.df, mask, tokens, self.genus_col, self.family_col)
        else:
            mask, note = self.base_mask, None
        self._set_subset(mask)
        n = int(mask.sum()) if mask is not None else len(self.df)
        self._applied_key, self._applied_info = key, {"n_labels": n, "region": note}
        return self._applied_info

    # ------------------------------------------------------------------
    def predict(self, views, tokens=None, key=None, k=200):
        """
        views : list of PIL images.
        tokens: set of genus/family names to restrict to (None = no region).
        key   : any stable identifier for `tokens` (avoids rebuilding the same scope twice).
        Returns (species_predictions, info) with info = {"n_labels", "region"}.
        """
        with self._lock:
            info = self._apply(tokens, key)
            preds = self.clf.predict(views, Rank.SPECIES, k=max(1, min(k, info["n_labels"])))
        return preds, info
