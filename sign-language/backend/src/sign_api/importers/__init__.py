"""Turn existing sign videos into training samples, so signs do not have to be recorded one by one.

    video.py       any video file -> landmark frames (MediaPipe, same models and hand assignment as the web app)
    folder.py      a folder of videos, one sub-folder per gloss
    signsuisse.py  the SGB-FSS Signsuisse DSGS lexicon (one reference video per sign and regional variant)

Needs the optional dependencies: `uv sync --extra import`.
"""
