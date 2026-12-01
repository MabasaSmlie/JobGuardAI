# JobGuard AI

JobGuard AI is a local Flask application that estimates the fraud risk of a job advert. It shows separate warning signs, suggests verification steps, and saves results to SQLite when the user chooses Save Result.

## Install and run

Use Python 3.12 on Windows. Run these commands from the project folder in PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe train_model.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py
```

If the Python launcher is unavailable, run the first command with the full path to your Python 3.12 executable and omit -3.12. Open http://127.0.0.1:5000. To select another port, set `$env:JOBGUARD_PORT = '5001'` before launching.

## Accounts and administration

Register with an email address and a password of at least 12 characters. Existing members can use the link **Previously used a username?** on the user sign-in page to update their account and keep their history. Admin sign-in uses the administrator username. A signed-in account is required to analyse adverts and view saved history. Existing browser-only history transfers on sign-in or registration when the original browser session is still present.

Create an administrator from the project folder. The command prompts for a username and hides password entry.

```powershell
.\.venv\Scripts\python.exe -m flask --app app:create_app create-admin
```

Use Admin sign in at /admin/login to open the Admin dashboard. Members sign in at /login. It shows the number of adverts each member currently has saved and a breakdown of member-saved adverts by risk. Public registration creates member accounts, and saved advert text stays private to the account that saved it.

## Job Safety Chat

The site-wide chat answers common job-scam questions about interview fees, recruiter verification, and steps to take after a suspected scam. It matches questions to prepared guidance and links to official sources. Messages stay in the current browser page, and the chat requires no external AI service.

## Architecture

Flask renders Jinja templates. CSS handles responsive layouts, and JavaScript provides the live character count, clear control, loading status, mobile menu and history confirmation. Advert text goes to the local Flask process, and the model runs there. Unsaved adverts are rendered back to the browser without being written to SQLite. A signed browser session identifies the account. Each account can see and manage only its own saved records. The history database and session signing key are stored in `instance/`.

Forms use server-side validation and CSRF tokens. Jinja escapes advert text and SQLite statements use bound parameters. This setup is intended for loopback use on a trusted machine.

## Machine learning

The supplied [Real or Fake Job Posting Prediction dataset](https://www.kaggle.com/datasets/shivamb/real-or-fake-fake-jobposting-prediction) has 17,014 legitimate and 866 fraudulent rows. Training reports source shape and missing values. It fills missing text, concatenates title, company profile, description, requirements and benefits, normalises whitespace and case, removes blank text, then removes exact duplicates and any text with conflicting labels.

A stratified 80/20 split uses seed 42. The pipeline fits unigram and bigram TF-IDF features and balanced Logistic Regression on the training partition only. The untouched holdout yields accuracy, fraud precision, fraud recall, F1, ROC-AUC and a confusion matrix. Binary metrics use the classifier’s default 0.50 decision threshold. The fitted pipeline and its evaluation report are saved together in `models/jobguard.joblib`. Load Joblib artifacts only from trusted sources.

The checker scores the optional job title and advert body. The optional company name is displayed and used for history search. The interface shows low risk below 30%, medium risk from 30% to below 65%, and high risk at 65% and above. These are interface thresholds. Class weighting and the lack of calibration mean the displayed percentage should not be read as a real-world fraud frequency.

## Demo and testing

1. Create an account, then open Home and select **Check Job Advert**.
2. Enter **Remote Support Assistant** and use this fictional advert: “Apply immediately. Pay a registration fee and send your passport to recruiter@gmail.com. We offer $350 per hour.”
3. Compare the model estimate with the independent warning-sign list and review the verification steps.
4. Use **Download PDF** on a fresh or saved result to keep a shareable report. Save the result, then find it in History by title or risk. Open it, delete it, or clear the history through the confirmation prompt.
5. Open **AI Model** to explain the holdout metrics, confusion matrix and class distribution.

The test suite exercises the trained classifier, rendered evaluation, opt-in storage, history filtering and deletion, browser-session isolation, input limits, CSRF and HTML escaping. It uses temporary databases.

## Limitations and responsible use

JobGuard AI cannot confirm the identity of a recruiter or whether a vacancy exists. Similar ads can remain across the split after exact deduplication. The source data may underrepresent current scam tactics, regions, industries and languages. Rules can flag genuine wording and miss paraphrased scams. Verify vacancies and contact details through independently sourced employer channels before applying. Remove any personal information you do not need to include in the checker.


## Free demo on Render

Connect this repository from **New Blueprint** in Render. The checked-in `render.yaml` creates a free web service. At setup, set `JOBGUARD_ADMIN_PASSWORD` to a new password of at least 12 characters. The hosted administrator username is `admin_jobguardai`. Render stores the password as an environment secret, and the application hashes it when provisioning an empty database. The local database and administrator password are separate.

The public URL appears on the Render service dashboard. This free demo can lose its registered accounts and saved analyses on restarts, spin-downs and redeploys.

## Persistent deployment on Render

1. Push the app source to a Git repository and connect it to a new Python **Web Service** on Render. The repository includes the trained model and evaluation report. Keep the original training CSV locally and use it to retrain when needed. Keep the SQLite database, local administrator account and signing key out of the repository.
2. Set the build command to `pip install -r requirements.txt gunicorn`.
3. Set the start command to `gunicorn --workers 1 --bind 0.0.0.0:$PORT 'app:create_app()'`.
4. Choose a paid instance, attach a persistent disk mounted at `/var/data`, and set `JOBGUARD_DATA_DIR=/var/data` and `JOBGUARD_SECURE_COOKIES=1` in the service environment.
5. Set `PYTHON_VERSION=3.12.10` and generate a random `JOBGUARD_SECRET` in Render.
6. After deployment, run `python -m flask --app app:create_app create-admin` from the Render service shell and choose a fresh administrator password.
7. Share the public HTTPS address shown on the service dashboard. The hosted app starts with its own accounts and saved history.

Render's free web service has an ephemeral filesystem, so accounts and saved analyses can disappear on restart or redeployment. A persistent disk keeps this SQLite-backed app's data across those events. Member email addresses are used for sign-in and are not verified by email.

See [Render’s Flask deployment guide](https://render.com/docs/deploy-flask) and [persistent disk instructions](https://render.com/docs/disks).