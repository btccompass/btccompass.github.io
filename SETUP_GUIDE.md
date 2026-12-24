# Setup guide (website only, no terminal)

Time needed: about 10 minutes, once.

## 1. Create the repository
1. Sign in at github.com. Click **+** (top right) → **New repository**.
2. Name it `btc-consensus`, choose **Public** (so the link opens without signing in), tick **Add a README file**, click **Create repository**.

## 2. Upload the files
1. Click **Add file** → **Upload files**.
2. Drag in `consensus_bot.py`, `requirements.txt` and `SETUP_GUIDE.md`, then click **Commit changes**.
3. Click **Add file** → **Create new file**.
4. In the name box type exactly `.github/workflows/daily_btc_alert.yml` (each `/` creates a folder).
5. Open the downloaded `daily_btc_alert.yml` in Notepad or TextEdit, copy everything, paste it into the big box, click **Commit changes**.

The bot **overwrites README.md** every run, so don't keep your own notes there.

## 3. Switch it on
1. Open the **Actions** tab (click the green button to enable workflows if asked).
2. Click **Daily BTC Consensus Alert** on the left → **Run workflow** → **Run workflow**.
3. Wait 1–3 minutes. A green tick means success.
4. Click the **Code** tab: your dashboard is on the main page.

**Bookmark `https://github.com/YOUR_USERNAME/btc-consensus`.** That is your daily link.

## If something goes wrong
| What you see | Fix |
|---|---|
| Red cross on "Save dashboard" (403) | Settings → Actions → General → Workflow permissions → **Read and write** → Save. |
| Some `⚠️ N/A` lines | Click the run → **run** → **Run bot** to read the reason. |

## Good to know
- It runs daily at 00:10 UTC (7:10 PM Eastern in winter, 8:10 PM in summer). GitHub often starts scheduled jobs late.
- GitHub can pause schedules in inactive public repositories. If the page stops updating, open **Actions** and re-enable.
