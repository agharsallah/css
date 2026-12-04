"""sign-api: sign language in. Landmarks from a camera -> signs (glosses) -> written German.

Pipeline (each stage is replaceable, see README.md):
    landmarks (frontend, MediaPipe)  ->  features.py   normalise body and hands into one vector per frame
                                     ->  segment.py    cut a clip into single signs at pauses
                                     ->  recognizers/  segment -> gloss candidates      (registry: dtw_knn, ...)
                                     ->  composers/    glosses -> German sentence       (registry: template, apertus)
"""

__version__ = "0.1.0"
