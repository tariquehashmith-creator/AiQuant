# AI Quant Labs UI registry

The coverage screen in apps/web/app defines the initial dark theme. Use the existing button component and Tailwind utilities for controls and spacing.

- Background #0a1017, raised panels #111c26, border #263440, text #ecf3f7 and secondary text #9caebb.
- Mint #69ead4 indicates healthy services and primary actions. Amber #ffba78 indicates exceptions. Always include status text.
- Segoe UI with tabular numerals. Use 14px body, 13px metadata, 18px panel heading and a responsive 26–36px page heading.
- Content width 1160px with 4% side gutters. Panels use 14px radius, 22px padding and 16px gaps. Stack panels and scroll tables locally on narrow screens.
- Keep paper mode, synthetic source, session date, IST processing time and audit ID distinguishable. Display raw INR prices to two decimals and a dash for missing values.
