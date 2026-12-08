"""The same receipt as examples/cafe_ar_en.json, built in Python."""

from pathlib import Path

from rtlprint import Receipt

HERE = Path(__file__).resolve().parent

RIYAL = "\u20c1"  # the new Saudi riyal sign (Unicode 17); the bundled Noto Naskh Arabic draws it
cols = [3, 1, 1.4]

receipt = (
    Receipt(paper="80mm", direction="rtl")
    .logo(HERE / "palm_logo.png", width="40%")
    .title("مقهى النخلة")
    .text("الرقم الضريبي / VAT No: 300123456700003", align="center", scale=0.85)
    .divider()
    .row("الصنف / Item", "الكمية", "السعر", bold=True, widths=cols)
    .row("قهوة عربية / Arabic coffee", 2, "30.00", widths=cols)
    .row("كعكة التمر / Date cake", 1, "12.50", widths=cols)
    .row("ماء / Water 500ml", 3, "6.00", widths=cols)
    .divider()
    .row("المجموع قبل الضريبة / Subtotal", f"42.17 {RIYAL}")
    .row("ضريبة القيمة المضافة 15% / VAT", f"6.33 {RIYAL}")
    .divider("double")
    .total("الإجمالي / Total", f"48.50 {RIYAL}")
    .zatca_qr("مقهى النخلة", "300123456700003", "2026-12-05T10:30:00Z", total="48.50", vat="6.33")
    .text("شكراً لزيارتكم", align="center")
    .text("Thank you for your visit", align="center")
)

if __name__ == "__main__":
    receipt.png("cafe_ar_en.png")
    with open("cafe_ar_en.bin", "wb") as f:
        f.write(receipt.escpos())  # send these bytes to the printer (USB, Bluetooth, TCP 9100)
