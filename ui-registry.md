# AI Quant Labs UI registry

The coverage screen in apps/web/app defines the initial dark theme. Use the existing button component and Tailwind utilities for controls and spacing.

- Background #0a1017, raised panels #111c26, border #263440, text #ecf3f7 and secondary text #9caebb.
- Mint #69ead4 indicates healthy services and primary actions. Amber #ffba78 indicates exceptions. Always include status text.
- Segoe UI with tabular numerals. Use 14px body, 13px metadata, 18px panel heading and a responsive 26–36px page heading.
- Content width 1160px with 4% side gutters. Panels use 14px radius, 22px padding and 16px gaps. Stack panels and scroll tables locally on narrow screens.
- Keep paper mode, synthetic source, session date, IST processing time and audit ID distinguishable. Display raw INR prices to two decimals and a dash for missing values.
- In the paper portfolio, keep the emergency stop visible outside the approval form. Pair every alert with its reason and recovery action. Show synthetic session dates separately from IST processing timestamps. Scroll wide order and ledger tables within their panels.
- The operations shell uses a collapsible sidebar, sticky portfolio controls and a status strip. Keep the account selector and emergency stop tied to the same portfolio. At narrow widths use the menu drawer and stack panels. Use the shared theme variables for text, surfaces and borders, and show the label alongside each status.
- Trial Center uses blue for Baseline and mint for Astra. Its emergency stop applies to both paired portfolios. Hide ordinary account controls on this route. Identify the execution mode and keep estimated interventions separate from ledger results.
- Real data at `/real` has its own navigation and status strip. Show database or fixture status, latest reviewed session, paid research state and paper stop. Use Data Center for evidence, Stock Explorer for prices, and Cost Center for actual charges and reservations. Keep NSE previews separate from saved research. Use the workspace selector to return to synthetic operations.
