# Qmart | Luxury E-Commerce Platform

A sophisticated, full-stack e-commerce application born from a passion for elegant design and high-performance web development. Qmart is specifically tailored for luxury retail, featuring a refined aesthetic and a robust backend.

## 🌟 Key Features
* **User Authentication:** Secure signup/login system with **Email OTP Verification**, plus **Continue with Google** sign-in.
* **Product Management:** Categorized luxury item listings with high-quality imagery.
* **Shopping Cart:** Fully functional cart system for managing selected items.
* **Order Tracking:** Seamless order placement and management.
* **Admin Dashboard:** Comprehensive backend management for products, users, and categories.
* **Responsive Design:** Beautifully styled using a luxury palette and Bootstrap.

## 🛠️ Tech Stack
* **Backend:** Python 3.12, Django
* **Database:** PostgreSQL (qmart_db)
* **Frontend:** HTML5, CSS3, Bootstrap 5
* **Tools:** Python-decouple (Environment Variables), Django-mathfilters

## 🔑 Google Sign-In Setup
1. In [Google Cloud Console](https://console.cloud.google.com/apis/credentials), create an **OAuth client ID** of type **Web application**.
2. Add the authorised redirect URI `http://127.0.0.1:8000/accounts/google/callback/` (and `https://<your-domain>/accounts/google/callback/` for production).
3. Add the keys to your `.env` file:
   ```
   GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=your-client-secret
   ```
4. Restart the server and click **Continue with Google** on the login or register page. (The button is always shown; until the keys are added it tells visitors Google sign-in isn't set up yet.)

Anyone with a verified Google email can sign in. A new email gets a new account; an existing email logs into that same account. Blocked accounts are still refused, and admins land on the dashboard. Google-only accounts have no password until the user sets one with "forget password".
