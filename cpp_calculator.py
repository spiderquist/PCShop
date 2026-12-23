import ctypes
import sys
from pathlib import Path

ROOT = Path(__file__).parent

if sys.platform == "win32":
    LIBRARY_PATH = ROOT / "order_calculator.dll"
elif sys.platform == "darwin":
    LIBRARY_PATH = ROOT / "liborder_calculator.dylib"
else:
    LIBRARY_PATH = ROOT / "liborder_calculator.so"

try:
    _library = ctypes.CDLL(str(LIBRARY_PATH))
except OSError as exc:
    raise RuntimeError(
        f"Не найдена библиотека C++: {LIBRARY_PATH.name}. "
        "Сначала соберите order_calculator.cpp по инструкции в README.md."
    ) from exc

_function = _library.calculate_order_total
_function.argtypes = [
    ctypes.POINTER(ctypes.c_int64),
    ctypes.POINTER(ctypes.c_int64),
    ctypes.c_size_t,
]
_function.restype = ctypes.c_int64


def calculate_order_total(items):
    """Calculate total from iterable of (unit_price, quantity) pairs."""
    pairs = list(items)
    if not pairs:
        return 0

    prices = []
    quantities = []
    for price, quantity in pairs:
        price = int(price)
        quantity = int(quantity)
        if price < 0 or quantity < 0:
            raise ValueError("Цена и количество не могут быть отрицательными")
        prices.append(price)
        quantities.append(quantity)

    price_array = (ctypes.c_int64 * len(prices))(*prices)
    quantity_array = (ctypes.c_int64 * len(quantities))(*quantities)
    result = _function(price_array, quantity_array, len(prices))
    if result < 0:
        raise ValueError("Некорректные данные или переполнение при расчёте заказа")
    return result
