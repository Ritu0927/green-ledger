"""Networked setup only. Verify every artifact before extraction or model loading."""

import hashlib
import sys
import tarfile
from pathlib import Path
from urllib.request import urlopen

BASE = (
    "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/"
)
PADDLE = "https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/"
FILES = {
    "eng.traineddata": (
        "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata",
        "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    ),
    "ch_PP-OCRv5_det_mobile.onnx": (
        BASE + "det/ch_PP-OCRv5_det_mobile.onnx",
        "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae",
    ),
    "en_PP-OCRv5_rec_mobile.onnx": (
        BASE + "rec/en_PP-OCRv5_rec_mobile.onnx",
        "c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8",
    ),
    "en_PP-OCRv5_mobile_rec.tar": (
        PADDLE + "en_PP-OCRv5_mobile_rec_infer.tar",
        "e595b4cf2ffad19fbb5a61ba345d63939577a3ab8717b6e5995642590c9101b4",
    ),
    "PP-OCRv5_mobile_det.tar": (
        PADDLE + "PP-OCRv5_mobile_det_infer.tar",
        "50446e5d01ac2a73d5319c89513281f6578414c888c602f9af13f93feefffc58",
    ),
}


def install():
    if sys.prefix == sys.base_prefix:
        raise RuntimeError("activate isolated environment")
    dest = Path(sys.prefix) / "models"
    dest.mkdir(exist_ok=True)
    for name, (url, sha) in FILES.items():
        path = dest / name
        if path.exists():
            raw = path.read_bytes()
        else:
            with urlopen(url, timeout=120) as response:
                raw = response.read(20000000)
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("model checksum " + name)
        if not path.exists():
            path.write_bytes(raw)
        if name.endswith(".tar"):
            with tarfile.open(path) as archive:
                for entry in archive:
                    if entry.isfile():
                        target = dest / entry.name
                        if target.exists():
                            if target.read_bytes() != archive.extractfile(entry).read():
                                raise ValueError(entry.name)
                        else:
                            archive.extract(entry, dest, filter="data")
        print("verified", name)


if __name__ == "__main__":
    install()
