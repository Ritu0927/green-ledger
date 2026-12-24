"""Pixel operations only. Transforms map displayed PDF points into processed pixels."""

import cv2 as cv
import numpy as np

cv.setNumThreads(1)


def bounds(box, matrix):
    x, y, r, b = box
    pts = np.array([[x, y, 1], [r, y, 1], [x, b, 1], [r, b, 1]]) @ np.array(matrix).T
    pts = pts[:, :2] / pts[:, 2:]
    return [round(float(v), 3) for v in [*pts.min(0), *pts.max(0)]]


def quality(image):
    g = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    h, w = g.shape
    edges = cv.Canny(g, 60, 150)
    lines = cv.HoughLinesP(
        edges, 1, np.pi / 1800, 60, minLineLength=w * 0.2, maxLineGap=10
    )
    angles = []
    weights = []
    if lines is not None:
        for x, y, u, v in lines.reshape(-1, 4):
            a = np.degrees(np.arctan2(float(v - y), float(u - x)))
            if abs(a) < 12:
                angles.append(a)
                weights.append(abs(u - x))
    return dict(
        blur=float(cv.Laplacian(g, cv.CV_32F).var()),
        contrast=float(g.std()),
        white=float((g > 242).mean()),
        skew=round(float(np.average(angles, weights=weights)), 3) if weights else 0.0,
    )


def prepare(image, size, profile):
    h, w = image.shape[:2]
    matrix = np.diag([w / size[0], h / size[1], 1.0])
    q = quality(image)
    if profile == "adaptive":
        ops = ["gray"]
        if abs(q["skew"]) > 0.25:
            ops += ["deskew"]
        if q["contrast"] < 34:
            ops += ["contrast"]
        if q["blur"] < 60:
            ops += ["sharpen"]
    elif profile == "basic":
        ops = ["gray", "contrast"]
    elif profile == "none":
        ops = []
    else:
        ops = profile.split("+")
    for op in ops:
        if op == "deskew":
            rot = cv.getRotationMatrix2D((w / 2, h / 2), q["skew"], 1.0)
            image = cv.warpAffine(
                image, rot, (w, h), borderValue=(255, 255, 255), flags=cv.INTER_CUBIC
            )
            matrix = np.vstack([rot, [0, 0, 1]]) @ matrix
        elif op == "resize":
            image = cv.resize(image, None, fx=1.5, fy=1.5, interpolation=cv.INTER_CUBIC)
            nh, nw = image.shape[:2]
            matrix = np.diag([nw / w, nh / h, 1]) @ matrix
            h, w = nh, nw
        else:
            g = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
            if op == "contrast":
                g = cv.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(g)
            elif op == "threshold":
                g = cv.threshold(g, 0, 255, cv.THRESH_BINARY + cv.THRESH_OTSU)[1]
            elif op == "local":
                g = cv.adaptiveThreshold(
                    g, 255, cv.ADAPTIVE_THRESH_GAUSSIAN_C, cv.THRESH_BINARY, 41, 12
                )
            elif op == "denoise":
                g = cv.medianBlur(g, 3)
            elif op == "sharpen":
                g = cv.addWeighted(g, 1.7, cv.GaussianBlur(g, (0, 0), 1.1), -0.7, 0)
            elif op == "close":
                g = cv.morphologyEx(g, cv.MORPH_CLOSE, np.ones((2, 2), np.uint8))
            elif op != "gray":
                raise ValueError(op)
            image = cv.cvtColor(g, cv.COLOR_GRAY2BGR)
    return image, matrix, q, ops
