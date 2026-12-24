"""Vendored subset of python-qrcode (v7.4.2, BSD licence, https://github.com/lincolnloop/python-qrcode).

Only the pure-Python QR matrix builder is included; image/PNG output and styles were removed.
"""
from app.qrlib.main import QRCode, make  # noqa
from app.qrlib.constants import ERROR_CORRECT_L, ERROR_CORRECT_M, ERROR_CORRECT_Q, ERROR_CORRECT_H  # noqa

__all__ = ["QRCode", "make", "ERROR_CORRECT_L", "ERROR_CORRECT_M", "ERROR_CORRECT_Q", "ERROR_CORRECT_H"]
