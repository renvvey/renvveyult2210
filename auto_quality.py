"""Per-face choices for Auto Quality. All coordinates are local to this call."""
import threading
import cv2
import numpy as np

_lock = threading.Lock()
_detector = None


def choose_size(face):
    eyes = np.linalg.norm(face.kps[1] - face.kps[0])
    box = getattr(face, 'bbox', None)
    span = float(eyes * 3)
    if box is not None:
        span = max(span, float(box[2] - box[0]))
    size = 128 if span < 100 else 256 if span < 300 else 512
    if size == 512:
        try:
            import torch
            if torch.cuda.is_available() and torch.cuda.mem_get_info()[0] < 1536 * 1024**2:
                size = 256
        except (ImportError, RuntimeError, AttributeError):
            size = 256
    return size


def detect_hands(frame):
    global _detector
    with _lock:
        if _detector is False:
            return []
        try:
            if _detector is None:
                import mediapipe as mp
                _detector = mp.solutions.hands.Hands(static_image_mode=True,
                    max_num_hands=4, min_detection_confidence=0.55)
            h, w = frame.shape[:2]
            scale = min(1., 960 / max(h, w))
            if scale < 1:
                frame = cv2.resize(frame, (max(1,round(w*scale)), max(1,round(h*scale))),
                                   interpolation=cv2.INTER_AREA)
            result = _detector.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            return [np.float32([(p.x*w, p.y*h) for p in hand.landmark])
                    for hand in result.multi_hand_landmarks or []]
        except Exception as error:
            print('[Auto Quality] Hand detection unavailable. Using existing masks:', error)
            _detector = False
            return []


def hand_mask(hands, matrix, size):
    mask = np.zeros((size, size), np.float32)
    for hand in hands:
        pts = cv2.transform(hand[None], matrix)[0]
        if not np.isfinite(pts).all():
            continue
        width = np.linalg.norm(pts[5] - pts[17])
        if width < 3:
            continue
        points = np.rint(pts).astype(np.int32)
        palm = cv2.convexHull(points[[0, 1, 2, 5, 9, 13, 17]])
        cv2.fillConvexPoly(mask, palm, 1.)
        # Each finger has its own contour so the spaces remain open.
        for start in (1, 5, 9, 13, 17):
            for j in range(3):
                thickness = max(1, round(width * (0.20 - 0.025*j)))
                cv2.line(mask, points[start+j], points[start+j+1], 1., thickness)
    if mask.any():
        soft = cv2.GaussianBlur(mask, (0, 0), max(.6, size/300))
        return np.maximum(mask, soft)
    return mask


def balance(swap, enhanced, original, keep, strength, face):
    # Sample central, visible areas only. Bound the correction for mixed lighting.
    n = swap.shape[0]
    y, x = np.ogrid[:n,:n]
    valid = ((x/n-.5)/.28)**2 + ((y/n-.55)/.34)**2 < 1
    if keep is not None:
        valid &= keep < .2
    if valid.sum() < n*n*.025:
        return swap, enhanced, strength
    gray = cv2.cvtColor(swap, cv2.COLOR_BGR2GRAY)
    detail = np.std(cv2.Laplacian(gray, cv2.CV_32F)[valid])
    pose = getattr(face, 'pose', None)
    profile = pose is not None and abs(float(pose[1])) > 35
    factor = float(np.clip(1.12 - detail/85, .58, 1.05))
    if profile:
        factor *= .8
    ratio = float(np.clip(strength * factor, 0, 1))
    delta = np.median(original[valid].astype(np.float32) - swap[valid], axis=0)
    offset = np.clip(delta * .35, -10, 10).astype(np.float32)
    def correct(image):
        return np.clip(np.rint(image.astype(np.float32)+offset),0,255).astype(np.uint8)
    if enhanced is not None:
        # Reintroduce a small amount of fine detail from the unenhanced swap.
        residual = cv2.subtract(gray, cv2.GaussianBlur(gray,(5,5),1), dtype=cv2.CV_32F)
        residual = cv2.resize(np.clip(residual,-10,10),enhanced.shape[1::-1])
        enhanced = correct(enhanced.astype(np.float32) + .25*residual[:,:,None])
    return correct(swap), enhanced, ratio
