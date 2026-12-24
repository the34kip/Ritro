import sys

import cv2
import qrcode


def detect(img):
    det = cv2.QRCodeDetector()
    data, pts, _ = det.detectAndDecode(img)
    if data and pts is not None:
        return data, pts.reshape(-1, 2)
    return None, None


def main():
    src = sys.argv[1]
    dst = sys.argv[2]
    img = cv2.imread(src)
    if img is None:
        print("IMAGE_NOT_READABLE")
        return 1
    data, pts = detect(img)
    if not data:
        for scale in (2, 3):
            big = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            data, pts = detect(big)
            if data:
                pts = pts / float(scale)
                break
    if not data:
        print("QR_NOT_FOUND")
        return 1
    x, y, w, h = cv2.boundingRect(pts.astype(int))
    pad = 14
    crop = img[max(0, y - pad): y + h + pad, max(0, x - pad): x + w + pad]
    crop_path = dst.replace(".png", "-crop.png")
    cv2.imwrite(crop_path, cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST))
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=20, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    qr.make_image(fill_color="black", back_color="white").save(dst)
    print("QR_OK")
    print("QR_LINK " + data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
