import cv2
import numpy as np

class AdaptivePreprocessor:
    """
    Normalizes frame for varying lighting and busy backgrounds.
    """

    def __init__(self):
        self.bg_subtractor = cv2.createBackgroundSubtractorMOG2(
            history=100, varThreshold=40, detectShadows=False
        )

    def normalize_lighting(self, frame):
        """CLAHE on L channel in LAB space — preserves color, lifts dark frames."""
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l = clahe.apply(l)
        enhanced = cv2.merge([l, a, b])
        return cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)

    def process(self, frame):
        frame = self.normalize_lighting(frame)
        return frame