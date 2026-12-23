# JULIANNA keychain ad
Vertical 1080x1920, 24 fps, 10 s. The keychain is a 3D model traced from the product photo.

    pip install bpy==5.3.1 shapely numpy opencv-python-headless   # Python 3.13
    for s in A B C D; do FAST=1 python ad.py $s frames --spp 16; done
    python finish.py frames out.mp4                               # needs ffmpeg

`shapes.py` letter/heart/plate outlines (mm); `ad.py` product, studio, render; `shots.py` lights and cameras; `bag.py` backpack; `finish.py` dissolves, grade, music.
Preview one frame: `python ad.py C prev --f 30 --pct 35`.
