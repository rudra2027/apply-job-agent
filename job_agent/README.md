# Job Application Agent

Scans job boards for DevOps / Platform / SRE / MLOps / AIOps / Forward Deployed Engineer
roles, tailors your resume and writes a cover letter per posting with Claude, finds a real
HR/recruiter contact at the company, and emails them your tailored resume + cover letter
directly — after you confirm on WhatsApp.

## Why email outreach instead of portal auto-apply

LinkedIn, Naukri, Instahyre, and Hirist were in an earlier version of this project, but have
been **removed**: LinkedIn's User Agreement explicitly bans bots/automation and the company
actively suspends accounts for it; Naukri runs active anti-bot detection; Instahyre/Hirist
are recruiter-matching platforms with likely similar defenses. None of that risk is worth
it. Their `.py` files still exist in `src/sources/` for reference, but `orchestrator.py` no
longer imports or calls them.

Note on "referrals": a real referral means an actual employee at the company vouching for
you internally — that requires a personal relationship and genuinely can't be automated.
What this agent does instead is the closest automatable equivalent: find the recruiter/HR/
hiring-manager's real email and reach out to them directly and personally, rather than
dropping your resume into an ATS's applicant queue. Not the same as a referral, but a much
warmer path than a portal form.

## How it works, source by source

| Source | How it works | Notes |
|---|---|---|
| Greenhouse / Lever | Public, unauthenticated JSON API per company | Add company slugs manually — no "search every company" endpoint exists |
| Work at a Startup (YC) | Read-only page scrape | Company field extraction is best-effort; may need tuning |
| SurelyRemote | Read-only page scrape, links straight to employer's own career page | Best source for domain-guessing since the link IS the employer's domain |
| LinkedIn / Naukri / Instahyre / Hirist | — | **Removed.** Disabled in `config/preferences.yaml`, not imported by the orchestrator |
| "Shyft" | Not found — no confirmed job board by this name | Disabled; tell me the URL and I'll wire it up |

For every new matching vacancy, the agent:

1. Tailors your resume + writes a cover letter for that specific posting (Claude).
2. Looks up an HR/recruiter contact at the company via **Hunter.io** (free tier), falling
   back to a generic `careers@company.com`-style guess if no named contact is found —
   clearly flagged as "unverified guess" in the WhatsApp message either way.
3. Renders the tailored resume to an actual PDF.
4. Sends you a WhatsApp message with **Send / Skip** buttons showing who it would email and
   how confident the contact match is.
5. On **Send**, emails that contact directly — cover letter as the body, resume PDF
   attached — from your own Gmail address.

Greenhouse/Lever need company slugs added manually in `config/preferences.yaml`:

```yaml
sources:
  greenhouse_lever:
    greenhouse_companies: ["stripe", "databricks"]
    lever_companies: ["netflix"]
```

## One-time setup

### 1. WhatsApp Cloud API (free tier, personal use)

1. Go to [developers.facebook.com](https://developers.facebook.com) → **Create App** → "Other" → "Business" → add the **WhatsApp** product.
2. Under WhatsApp → **API Setup**, add `+91 95892 11541` as a verified recipient (free, up to
   5 numbers) — you'll get a code by WhatsApp/SMS to confirm it's yours.
3. Copy the **temporary access token** and **Phone number ID** into `.env`
   (`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`). The temp token expires in 24h —
   once deployed, generate a longer-lived one under App Settings → WhatsApp →
   Configuration → System User token.
4. Pick any random string for `WHATSAPP_VERIFY_TOKEN`.
5. Set `WHATSAPP_RECIPIENT_NUMBER=919589211541` (no `+`, no spaces).

### 2. Anthropic API key

Set `ANTHROPIC_API_KEY` in `.env` (you said you already have one).

### 3. Hunter.io (free tier — 25 lookups/month)

1. Sign up free at [hunter.io](https://hunter.io) (no card required) — this is your account
   to create, I can't do it for you.
2. Dashboard → API → copy your API key into `.env` as `HUNTER_API_KEY`.
3. The agent caches one lookup per company domain (see `src/contacts.py`), so 25/month
   covers roughly 25 *distinct companies*, not 25 job postings — multiple postings from the
   same company reuse the cached contact.

### 4. Gmail App Password (to send outreach emails from your own address)

1. Turn on 2-Step Verification on the Google account you want to send from, if not already
   on: [myaccount.google.com/security](https://myaccount.google.com/security).
2. Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords),
   create one (name it anything, e.g. "job-agent"), copy the 16-character password.
3. Set `GMAIL_ADDRESS` (your full Gmail address) and `GMAIL_APP_PASSWORD` (that 16-character
   code, not your normal Gmail password) in `.env`.
4. Consumer Gmail caps around 500 recipients/day — far above what a personal job search
   needs, just flagging it exists.

### 5. Deploy to Render (free tier)

1. Push this folder to a new GitHub repo.
2. [render.com](https://render.com) → **New** → **Blueprint** → connect the repo (reads
   `render.yaml` automatically).
3. Render prompts for each `sync: false` env var — paste values **directly into Render's
   dashboard**, never into a committed file or into chat with any assistant.
4. Once deployed, your webhook URL is `https://<your-service>.onrender.com/webhook`. Back in
   the Meta developer app → WhatsApp → Configuration → Webhook, paste that URL, paste your
   `WHATSAPP_VERIFY_TOKEN`, click **Verify and Save**, then subscribe to the `messages` field.
5. **Keep it awake:** free Render web services sleep after 15 min idle and lose anything not
   durably persisted. Sign up free at [uptimerobot.com](https://uptimerobot.com), add an
   HTTP(s) monitor hitting `https://<your-service>.onrender.com/` every 5 minutes. This keeps
   the 3-minute scan schedule actually running and keeps `seen_jobs.db` (dedupe +
   contact cache) from resetting.

### 6. First run

Hit `POST https://<your-service>.onrender.com/scan-now` to trigger one scan immediately
rather than waiting up to 3 minutes, and confirm a WhatsApp message arrives.

## Local testing (optional, before deploying)

```bash
pip install -r requirements.txt
cp .env.example .env   # fill in your real values, never commit this file
python main.py         # runs one scan cycle, no webhook (Send/Skip buttons won't work locally without a tunnel)
```

To test the webhook locally: `uvicorn app:app --reload`, expose it with `ngrok http 8000`,
point Meta's webhook config at the ngrok URL temporarily.

## Editing your resume data

`config/resume_profile.yaml` is the ground truth Claude tailors from — it never invents
experience that isn't there. Edit it directly if your resume changes.

## Known limitations

- Domain-guessing (`src/contacts.py: guess_domain`) is most reliable for SurelyRemote
  (link goes straight to the employer's site) and Greenhouse/Lever (slug usually matches the
  domain). Work at a Startup postings often stay on workatastartup.com itself, making the
  guess less reliable there — you'll see more "unverified guess" flags for that source.
- Hunter.io's free tier is 25 lookups/month; the per-domain cache in `seen_jobs.db` makes
  this go much further, but a high-volume week across many distinct companies can still
  exhaust it — the pattern-fallback (`careers@domain.com`) kicks in automatically when it does.
- `seen_jobs.db` (dedupe + contact cache) lives on Render free tier's ephemeral disk — see
  the uptime-pinger note above for why that matters.
- No true "referral" mechanism exists here by design — see the note at the top.
