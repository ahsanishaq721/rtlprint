# Arabic and right-to-left in Android apps (POS screens, receipt previews)

Rules for an Android app that shows Arabic (or Urdu, Persian) next to prices, VAT numbers and
codes. Each rule is a mistake seen in a shipped point-of-sale app, then the fix.

## Layout direction

1. **Let the platform decide direction.** Set `android:supportsRtl="true"` in the manifest and
   use `start`/`end` (`marginStart`, `paddingEnd`, `layout_constraintStart_toStartOf`) everywhere.
   Do not call `setLayoutDirection()` view by view from a flag read off the server; one source of
   truth (the app locale) read before any view is built.
2. **Turn the lint checks into errors:** `RtlHardcoded`, `RtlSymmetry`, `RtlCompat`,
   `RtlEnabled`. They cover XML and Views only; Android Lint has no Compose RTL check, so review
   Compose code by hand.
3. **Force left-to-right only on islands:** prices, amounts, phone numbers, VAT numbers, codes.
   Views: `android:layoutDirection="ltr"` (and `textDirection="ltr"`) on that one view.
   Compose: `CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) { ... }`
   around that one element only.
4. **Mixed text:** set text direction once in the theme or style, not per list row.
   Compose: `TextStyle(textDirection = TextDirection.Content)`; Views: `textDirection="firstStrong"`.
5. **Icons that point** (back, forward, arrows) need `android:autoMirrored="true"`.

## Changing the language

6. **Apply a locale the supported way:** `AppCompatDelegate.setApplicationLocales(
   LocaleListCompat.forLanguageTags("ar"))` (AppCompat 1.6+), which also saves it. Calling
   `createConfigurationContext()` and throwing the result away changes nothing.

## Numbers inside Arabic text

7. **Isolate numbers and codes** inside Arabic sentences, or `VAT 15%` and `300123456700003`
   come out in the wrong order: `BidiFormatter.getInstance().unicodeWrap(value)` (androidx.core),
   or wrap the value in U+2068 FIRST STRONG ISOLATE ... U+2069 POP DIRECTIONAL ISOLATE.
8. **Machine formats vs display formats.** Anything a machine reads (XML, JSON, QR codes, API
   calls, file names) is formatted with `Locale.ROOT`; only text shown to people uses the user's
   locale. A bare `String.format("%.2f", x)` in an Arabic locale can write Arabic-Indic digits
   into an invoice file or a QR code.
9. **Normalise typed digits before parsing.** Arabic keyboards type U+0660-U+0669 (٠-٩), Persian
   and Urdu ones U+06F0-U+06F9 (۰-۹), and the Arabic decimal separator U+066B (٫). Map them to
   ASCII `0-9` and `.` before `toBigDecimal()`, or valid input fails.
10. **Money is `BigDecimal`** with an explicit `RoundingMode`; prove a rounding difference before
    blaming the language.

## Currency and names

11. **Saudi riyal sign = U+20C1** (Unicode 17, Sep 2025). Write it as an escape (`"\u20c1"`) and
    ship a font that has it (Noto Naskh Arabic v2.021 or newer); keep `SAR` in data. Whether a
    given Android version's system fonts draw U+20C1 was not checked: test on the target devices.
    U+20C0 is the som sign, not the riyal.
12. **One helper for bilingual names** (`nameAr` / `nameEn` with a fallback when one is empty),
    chosen by the app language, used on every screen, not picked ad hoc per screen.

## Printing

Draw receipts off the main thread on a `Canvas` (or with `StaticLayout`) at the printer's exact
width (384 dots for 58 mm, 576 for 80 mm); do not inflate full Views just to take a bitmap of
them. RtlPrint does this drawing in Python today; a Kotlin version is planned.
