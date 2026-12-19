# Landing page

`index.html` is one self-contained file (only Google Fonts load from outside). Any static host works.

## Put it online

- **Netlify Drop** (fastest, free): open app.netlify.com/drop and drag the `site` folder in. You get a live URL in seconds; connect your own domain later.
- **Cloudflare Pages** (free): create a project, upload the `site` folder.
- **GitHub Pages**: needs a public repo or a paid GitHub plan for private repos. Point Pages at this folder.

## Links to send prospects

The page reads a few link endings:

| Link ending | Opens |
|---|---|
| (none) | Chinese, top of page |
| `#en` | English |
| `#firm` / `#ngo` | Accounting-firm or NGO section |
| `#en-firm` / `#en-ngo` | English, jumping to that section |
| `?lang=en` | English (self-hosted only) |

WhatsApp buttons prefill a message that matches the language and the section (SME, firm or NGO).

## Before you share it widely

- Add your SSM registration number to the footer.
- Swap the hotmail address for an email on your own domain.
- Add analytics (for example Plausible or GA4) once it is on your own domain, so you can see which links bring calls.
