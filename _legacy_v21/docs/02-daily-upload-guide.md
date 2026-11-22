# Daily upload guide (for media buyers)

**Time needed:** about 3 minutes a day once the two saved exports exist. One-time setup: about 20 minutes.

**The rule that makes this easy:** upload files exactly as the platform gives them to you. Do not open
them in Excel, do not rename columns, do not delete rows. File names do not matter. The system reads the
columns to work out what each file is, and tells you immediately if something is missing.

## What to upload, and how often

| # | File | From | How often | Why it is needed |
|---|---|---|---|---|
| 1 | **Meta ads export**: ad level, one row per ad per day, **last 7 days** | Ads Manager | Every day | Everything about spend, clicks and purchases |
| 2 | **Orders export**: **last 7 days** | WooCommerce | Every day | The store's own truth: checks the pixel, shows refunds and failed payments |
| 3 | **Site behaviour export**: landing pages, last 7 days | GA4 (or your analytics tool) | Once a week (Monday) | Which page loses visitors, mobile vs desktop |
| 4 | **Creative files**: each new image or video | Your computer | Only when you launch something new | Lets the analysis look at the actual ad, not only its numbers |
| 5 | **A note**: what you changed and why | You | Whenever you change something | Results only make sense next to the changes that caused them |

**Why 7 days and not just yesterday?** Meta keeps revising recent days: a purchase made today can be
credited to an ad seen four days ago. Each upload replaces the previous version of those days, so the
numbers stay correct without anyone doing anything.

## Where to put the files

Either of these (your manager will tell you which is in use):

- **Upload tab:** open the team's address, choose your site in the list on the left, open **Upload**,
  and drag all files into the box (or open the private link you were given, if your manager uses
  those). Each file is checked on the spot;
  green means done, amber means "loaded, but something is missing", red means "not loaded, here is the fix".
- **Folder:** drop the files into `inbox/<your id>/`.

## One-time setup

### A. Meta Ads Manager: save the export once

1. Open **Ads Manager → Ads** tab (the ad level, not campaigns or ad sets).
2. **Breakdown → By time → Day.**
3. **Columns → Customize columns.** Tick the columns below, then tick **Save as preset** and name it `adlab daily`.
4. Date range: **Last 7 days.**
5. **Reports → Export table data → .csv** (or .xlsx).

Tip: in **Ads Reporting** you can save this as a report and schedule it to be emailed to you every
morning, so the daily work is "download attachment, drag to the Upload tab".

**Columns for the `adlab daily` preset** (Meta's exact labels change from time to time; pick the closest):

| Group | Columns |
|---|---|
| Required IDs and names | Campaign name, **Campaign ID**, Ad set name, **Ad set ID**, Ad name, **Ad ID** |
| Required delivery | Amount spent, Impressions, Reach, Frequency |
| Required funnel | Link clicks, Landing page views, Content views, Adds to cart, Checkouts initiated, Purchases, Purchases conversion value |
| Settings (strongly recommended) | Ad set delivery, Ad delivery, Ad set budget, Ad set budget type, Campaign budget, Bid strategy, Attribution setting, Last significant edit |
| Video (if you run video) | 3-second video plays, ThruPlays, Video plays at 25% / 50% / 75% / 100%, Video average play time |
| Quality | Quality ranking, Engagement rate ranking, Conversion rate ranking |
| Ad copy (saves a separate upload) | Body, Headline, Call to action, Website URL, URL parameters |

Do **not** add other breakdowns (age, placement, country) to this export. They multiply the rows; the
system will add them back together, but reach becomes approximate.

### B. Put tracking parameters on every ad (once per ad)

In each ad, section **Tracking → URL parameters**, paste exactly:

```
utm_source=facebook&utm_medium=paid&utm_campaign={{campaign.id}}&utm_term={{adset.id}}&utm_content={{ad.id}}
```

Meta fills in the IDs automatically. This is what lets the store say "this order came from this ad".

### C. WooCommerce: an orders export that includes where the order came from

WooCommerce records the source of each order (order attribution; on by default in current versions,
under WooCommerce → Settings → Advanced → Features). The export needs to include those fields.

Use any export tool that can add order meta fields and save the selection as a profile (for example the
free plugin *Advanced Order Export For WooCommerce*). Fields to include:

| Needed | Field |
|---|---|
| Required | Order ID (or number), Order date, Order status, Order total |
| Strongly recommended | Order refund amount, Currency, Payment method, Billing country, Coupon code, Customer email |
| Attribution (order meta) | `_wc_order_attribution_utm_source`, `_utm_medium`, `_utm_campaign`, `_utm_term`, `_utm_content`, `_source_type`, `_device_type`, `_session_entry` |
| Optional | SKU, Item name, Quantity (one row per item is fine) |

Include **all statuses** (failed, pending and cancelled orders are how payment problems are found).
Date range: last 7 days.

**Privacy.** Only the fields in the table above are ever read. Every other column in the file (names,
addresses, phone numbers, notes) is ignored and never stored. The email is turned into an anonymous
code (to tell new from returning customers), landing-page links are kept without their query string,
and the original file is deleted after loading. You do not need to remove columns yourself, but you may.

### D. Site behaviour (weekly)

In GA4: **Reports → Engagement → Landing page**, last 7 days, add the secondary dimensions **Date** and
**Device category** (and **Session source / medium** if you can), then **Share → Download file → CSV**.
Any tool is fine as long as the export has Sessions and, ideally, Landing page, Date and Device.

### E. Creative files

Name each file starting with the ad's creative code, the same code that starts the ad name:
`C012_ingredient-story.mp4` belongs to ad `C012_VID_ingredient-story_h3_v2`. For a video, also upload
one still image of its first frame (`C012_first-frame.jpg`): the first three seconds decide whether
people watch. Naming rules are in `docs/03-naming-and-utm.md`.

## When a file is refused

The message always says what is wrong and how to fix it. The common ones:

| Message says | Cause | Fix |
|---|---|---|
| "no ID columns" | Campaign ID / Ad set ID / Ad ID not in the column preset | Add them to the preset, export again |
| "There is no date column" | Breakdown by Day was not switched on | Breakdown → By time → Day |
| "IDs are damaged … Excel" | The file was opened and saved in Excel | Upload the original download |
| "Each row covers several days" | Same as above: no daily breakdown | Breakdown → By time → Day |
| "could not tell what this file is" | A different report, or a screenshot/PDF | Use the saved `adlab daily` export |
| "identical file already loaded" | You uploaded the same file twice | Nothing to do |
| "already on file from a more recent export" | You uploaded an older export after a newer one | Nothing to do: the newer numbers are kept |
| "The file could not be read" | The download was cut off or damaged | Export again and upload the fresh file |

If a column is reported as missing although you ticked it, send the first line of the file to your
manager: the label may have changed, and a new label is a one-line addition to `config/columns.toml`.
