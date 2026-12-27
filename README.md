# AdStudio — AI Product Ad Generator (Demo Mode)

A single-page Streamlit app where creative and brand teams write a brief, add a tagline,
logo and description to a product ad, rate it, and keep it in a library.

**Demo Mode:** no AI model is called and no API key is needed. Each category shows one
pre-made illustration of a fictional brand. The provider you pick is recorded as the
*intended* provider only. The prompt and reference image are collected but do not change
the picture. Customization, ratings, downloads and the library work for real.

## Run locally
Python 3.10 or newer.

    pip install -r requirements.txt
    streamlit run app.py

## Library storage
- **Default (and on Streamlit Community Cloud):** the library lives in session memory,
  private to one browser session, up to 30 items. Refreshing, closing the tab, or an app
  restart clears it. Download anything you want to keep.
- **Optional, your own computer only:** saves images and `metadata.json` in `library/`
  so they survive restarts. This folder is shared by everyone using that server, so never
  turn it on for a public app.

      # macOS / Linux
      ADSTUDIO_LOCAL_SAVE=1 streamlit run app.py
      # Windows PowerShell
      $env:ADSTUDIO_LOCAL_SAVE="1"; streamlit run app.py

Community Cloud's local files are not guaranteed to persist across restarts or redeploys.

## Deploy on Streamlit Community Cloud (free)

### 1. Put the code on GitHub
Create an empty repository named `AdStudio` at github.com (no README or .gitignore).
Then, from inside this folder:

    git init
    git add .
    git commit -m "Add AdStudio demo"
    git branch -M main
    git remote add origin https://github.com/YOUR_USERNAME/AdStudio.git
    git push -u origin main

No Git? Use **Add file > Upload files** on the repository page. Upload the *contents* of
this folder, not the folder itself. `.streamlit` and `.gitignore` are hidden files
(show them with Cmd+Shift+. on macOS, or View > Hidden items on Windows).

`app.py`, `requirements.txt` and `.streamlit/` must be at the repository root.

### 2. Deploy
1. Sign in at https://share.streamlit.io with GitHub and authorize access.
2. Click **Create app**, then choose that you already have an app.
3. Repository `YOUR_USERNAME/AdStudio`, branch `main`, main file `app.py`.
4. Under **Advanced settings**, keep Python 3.12. No secrets are needed.
5. Click **Deploy** and wait for the build to finish.
6. Open the public URL in a private window and run one generate, save and download.

Later pushes to `main` update the app.

## Adding a real image API later
Replace the body of `generate_advertisement()` in `app.py`, returning a Pillow image and
the real generator name. Add the provider's SDK to `requirements.txt`. Put the key in the
app's **Secrets** settings (locally `.streamlit/secrets.toml`, already git-ignored) and
read it with `st.secrets["OPENAI_API_KEY"]`. Update the Demo Mode labels at the same time.

## Sample assets
`assets/food.jpg`, `drinks.jpg`, `cosmetics.jpg` are simple illustrations of fictional
brands. To use your own, replace them with square JPGs under the same names, and only use
images you have the right to publish.

## How the code is organised (`app.py`)
| Part | Functions |
|---|---|
| Image handling | `load_upload`, `compose_ad` |
| Generation | `build_request`, `generate_advertisement` |
| Storage | `save_creative`, `delete_creative` |
| Page | `brief_column`, `preview_column`, `library_section` |

## About the product
- **Target users:** non-technical brand marketing and creative teams.
- **Business value:** one simple place to write a consistent brief, mock up ad variants
  with brand elements, and collect ratings before spending on generation.
- **Limitations:** no real AI generation; one sample per category; temporary library;
  no accounts or team sharing; ratings are not analysed; the built-in font does not
  support every script or symbol (for example the rupee sign).
