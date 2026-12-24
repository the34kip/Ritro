import sys

import cv2


def main():
    img = cv2.imread(sys.argv[1])
    if img is None:
        print("IMAGE_NOT_READABLE")
        return 1
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, th = cv2.threshold(gray, 190, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (31, 31))
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    w_img = img.shape[1]
    best = None
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w < 70 or h < 70 or w > 480 or h > 480:
            continue
        ar = w / float(h)
        if ar < 0.75 or ar > 1.33:
            continue
        if x < w_img * 0.3:
            continue
        area = w * h
        if best is None or area > best[4]:
            best = (x, y, w, h, area)
    if not best:
        print("QR_BOX_NOT_FOUND")
        return 1
    x, y, w, h, _ = best
    print("QR_BOX %d %d %d %d" % (x + w // 2, y + h // 2, w, h))
    return 0


if __name__ == "__main__":
    sys.exit(main())
