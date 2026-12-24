import sys
from pathlib import Path
from typing import Protocol

import cv2 as cv
import numpy as np

MODELS = Path(sys.prefix) / "models"


class Recognizer(Protocol):
    version: str

    def recognize(self, image: np.ndarray) -> list: ...


class Tesseract:
    def __init__(self, psm=11):
        import tesserocr as tess

        if not (MODELS / "eng.traineddata").is_file():
            raise FileNotFoundError("Install eng.traineddata")
        self.api = tess.PyTessBaseAPI(path=str(MODELS), lang="eng", psm=psm, oem=1)
        self.api.SetVariable("classify_enable_learning", "0")
        self.version = tess.tesseract_version().splitlines()[0] + " eng-fast"

    def recognize(self, image):
        from tesserocr import RIL

        h, w = image.shape[:2]
        pixels = cv.cvtColor(image, cv.COLOR_BGR2RGB).tobytes()
        self.api.SetImageBytes(pixels, w, h, 3, w * 3)
        self.api.Recognize()
        it = self.api.GetIterator()
        rows = []
        if it and not it.Empty(RIL.WORD):
            while True:
                s = it.GetUTF8Text(RIL.WORD)
                if s and s.strip():
                    rows.append((s, it.BoundingBox(RIL.WORD), it.Confidence(RIL.WORD)))
                if not it.Next(RIL.WORD):
                    break
        self.api.Clear()
        return rows


class Paddle:
    version = "PP-OCRv5_mobile_det + en_PP-OCRv5_mobile_rec"

    def __init__(self, psm=11):
        import paddle.inference as pi
        import yaml

        def load(name):
            base = MODELS / (name + "_infer")
            if not (base / "inference.json").is_file():
                raise FileNotFoundError(name)
            c = pi.Config(
                str(base / "inference.json"), str(base / "inference.pdiparams")
            )
            c.disable_gpu()
            c.disable_glog_info()
            c.set_cpu_math_library_num_threads(1)
            return pi.create_predictor(c)

        self.det = load("PP-OCRv5_mobile_det")
        self.rec = load("en_PP-OCRv5_mobile_rec")
        self.chars = (
            [""]
            + yaml.safe_load(
                (MODELS / "en_PP-OCRv5_mobile_rec_infer/inference.yml").read_text()
            )["PostProcess"]["character_dict"]
            + [" "]
        )

    def predict(self, model, batch):
        model.get_input_handle(model.get_input_names()[0]).copy_from_cpu(
            np.ascontiguousarray(batch, dtype="float32")
        )
        model.run()
        return model.get_output_handle(model.get_output_names()[0]).copy_to_cpu()

    def recognize(self, image):
        h, w = image.shape[:2]
        dh, dw = [max(32, round(n * 960 / max(w, h) / 32) * 32) for n in [h, w]]
        x = cv.resize(image, (dw, dh)).astype("float32") / 255.0
        prob = self.predict(
            self.det,
            ((x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).transpose(2, 0, 1)[
                None
            ],
        )[0, 0]
        contours = cv.findContours(
            (prob > 0.3).astype("uint8"), cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE
        )[0]
        boxes = []
        for contour in contours[:1000]:
            x, y, a, b = cv.boundingRect(contour)
            if min(a, b) < 3 or prob[y : y + b, x : x + a].mean() < 0.48:
                continue
            pad = 1.5 * cv.contourArea(contour) / max(1, cv.arcLength(contour, True))
            box = (
                max(0, int((x - pad) * w / dw)),
                max(0, int((y - pad) * h / dh)),
                min(w, int((x + a + pad) * w / dw)),
                min(h, int((y + b + pad) * h / dh)),
            )
            boxes.append(box)
        rows = []
        boxes.sort(key=lambda z: (z[2] - z[0]) / (z[3] - z[1]))
        for i in range(0, len(boxes), 8):
            group = boxes[i : i + 8]
            widths = [min(1024, round(48 * (u - x) / (v - y))) for x, y, u, v in group]
            batch = np.zeros((len(group), 48, max(320, max(widths)), 3), np.float32)
            for j, ((x, y, u, v), width) in enumerate(zip(group, widths)):
                batch[j, :, :width] = (
                    cv.resize(image[y:v, x:u], (width, 48)).astype("float32") / 127.5
                    - 1
                )
            scores = self.predict(self.rec, batch.transpose(0, 3, 1, 2))
            if scores.shape[-1] != len(self.chars):
                raise ValueError("CTC dictionary mismatch")
            for box, score in zip(group, scores):
                ids = score.argmax(axis=1)
                keep = (ids != 0) & np.r_[True, ids[1:] != ids[:-1]]
                text = "".join(self.chars[n] for n in ids[keep])
                if text.strip():
                    rows.append((text, box, float(score.max(axis=1)[keep].mean())))
        return rows


class Onnx(Paddle):
    version = Paddle.version + " / RapidAI ONNX 3.10.0"

    def __init__(self, psm=11):
        import onnxruntime as ort
        import yaml

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1

        def load(name):
            return ort.InferenceSession(
                str(MODELS / name),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )

        self.det = load("ch_PP-OCRv5_det_mobile.onnx")
        self.rec = load("en_PP-OCRv5_rec_mobile.onnx")
        self.chars = (
            [""]
            + yaml.safe_load(
                (MODELS / "en_PP-OCRv5_mobile_rec_infer/inference.yml").read_text()
            )["PostProcess"]["character_dict"]
            + [" "]
        )

    def predict(self, model, batch):
        return model.run(
            None,
            {model.get_inputs()[0].name: np.ascontiguousarray(batch, dtype="float32")},
        )[0]
