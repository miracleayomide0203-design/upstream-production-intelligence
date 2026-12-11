# Open the Power BI project (Author: Olumuyiwa Ayomide Olorunfemi)

## Option 1: Power BI project (model, measures and pages ready)
1. Install the latest **Power BI Desktop** (free, Windows). Microsoft Store version recommended.
2. Unzip the folder fully first. Do not open files from inside the zip.
3. Double-click **`UpstreamIQ.pbip`**.
   - If you see "Power BI Project files require a preview feature": File > Options and settings > Options > Preview features > tick **Power BI Project (.pbip) save option** > OK, restart, open again.
4. Click **Refresh** on the Home ribbon. The data is embedded in the project, so no folder or path setup is needed.
5. The orange and charcoal theme is already applied. To reapply it: View > Themes > Browse for themes > `Upstream_Theme.json`.
6. The 8 report pages and their visuals are already built. If a yellow banner says objects need refreshing, click **Refresh now**.
7. File > Save as > **UpstreamIQ.pbix**.

## Option 2: if Option 1 shows any error
1. Open Power BI Desktop > Get data > **Excel workbook** > `UpstreamIQ_Data.xlsx`.
2. Tick all sheets > Load.
3. Create the relationships listed in `POWER_BI_BUILD_GUIDE.md` (Model view, drag key to key).
4. New table: paste `DimDate` from `measures.dax`; new measures: paste the rest of `measures.dax`.
5. Save as **UpstreamIQ.pbix**.

If an error appears, copy its exact text (or take a screenshot) so it can be fixed precisely.
