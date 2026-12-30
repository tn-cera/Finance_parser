"""Local OCR. Load handwriting weights only on request."""
from functools import lru_cache
import subprocess
import cv2
import numpy as np
from PIL import Image


def lines(image):
    gray = np.asarray(image.convert('L'))
    _, ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    active = (ink > 0).sum(axis=1) > max(2, image.width * .003)
    joined = cv2.morphologyEx(active.astype('uint8')[:, None], cv2.MORPH_CLOSE,
                              np.ones((max(3, image.height // 150), 1), 'uint8'))
    edges = np.flatnonzero(np.diff(np.r_[0, joined.ravel(), 0]))
    for top, bottom in edges.reshape(-1, 2):
        if bottom - top < 5:
            continue
        x, _, w, _ = cv2.boundingRect(ink[top:bottom])
        yield image.crop((max(0, x-5), max(0, top-4), min(image.width, x+w+5),
                          min(image.height, bottom+4)))


@lru_cache(maxsize=1)
def handwriting():
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    name = 'microsoft/trocr-small-handwritten'
    return TrOCRProcessor.from_pretrained(name), VisionEncoderDecoderModel.from_pretrained(name).eval()


def read(image, handwritten=False):
    if handwritten:
        import torch
        processor, model = handwriting()
        results = []
        with torch.inference_mode():
            for line in lines(image):
                pixels = processor(images=line.convert('RGB'), return_tensors='pt').pixel_values
                ids = model.generate(pixels, max_new_tokens=80)
                results.append(processor.batch_decode(ids, skip_special_tokens=True)[0])
        return '\n'.join(results)
    gray = np.asarray(image.convert('L'))
    if image.width < 1100:
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    data = cv2.imencode('.png', gray)[1].tobytes()
    result = subprocess.run(['tesseract', 'stdin', 'stdout', '-l', 'eng', '--psm', '6'],
                            input=data, capture_output=True, timeout=30, check=True)
    return result.stdout.decode().strip()
