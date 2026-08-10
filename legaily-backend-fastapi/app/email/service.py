"""Transactional email — migrated from
legaily-backend-node/config/nodemailer.js + config/htmltemplate.js
(see migration/plan.md §1, §4 Phase 2).

Used by app/documents/service.upload_file, same as Node's
uploadFileToFirestore called mailOptions(email, folderName) after a
successful upload.
"""
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

from app.core.config import settings


def _greeting_for_hour(hour: int) -> str:
    # Ported from nodemailer.js's mailOptions() verbatim, including the
    # slightly odd "Good night" for the 18:00-04:59 range.
    if 5 <= hour < 12:
        return "Good morning"
    elif 12 <= hour < 18:
        return "Good evening"
    return "Good night"


def _html_body(date: str, greeting: str, unique_id: str) -> str:
    """Direct port of htmltemplate.js's template literal, with ${date},
    ${greeting}, ${uniqueID} replaced by str.format placeholders."""
    return f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta http-equiv="X-UA-Compatible" content="ie=edge" />
    <title>Static Template</title>

    <link
      href="https://fonts.googleapis.com/css2?family=Poppins:wght@300;400;500;600&display=swap"
      rel="stylesheet"
    />
  </head>
  <body
    style="
      margin: 0;
      font-family: 'Poppins', sans-serif;
      background: #ffffff;
      font-size: 14px;
    "
  >
    <div
      style="
        max-width: 680px;
        margin: 0 auto;
        padding: 45px 30px 60px;
        background: #f4f7ff;
        background-image: url(https://th.bing.com/th/id/OIP.XsWzpxPQlFBpPREWobZ4KwHaFj?rs=1&pid=ImgDetMain);
        background-repeat: no-repeat;
        background-size: 800px 452px;
        background-position: top center;
        font-size: 14px;
        color: #434343;
      "
    >
      <header>
        <table style="width: 100%">
          <tbody>
            <tr style="height: 0">
              <td>
                <img
                  alt=""
                  src="https://test.insighttellers.com/media/odopLogo.png"
                  width="150px"
                />
              </td>
              <td style="text-align: right">
                <span style="font-size: 16px; line-height: 30px; color: #ffffff"
                  >{date}</span
                >
              </td>
            </tr>
          </tbody>
        </table>
      </header>

      <main>
        <div
          style="
            margin: 0;
            margin-top: 70px;
            padding: 92px 30px 80px;
            background: #ffffff;
            border-radius: 30px;
            text-align: center;
          "
        >
          <div style="width: 100%; max-width: 489px; margin: 0 auto">
            <h1
              style="
                margin: 0;
                font-size: 24px;
                font-weight: 600;
                color: #1f1f1f;
              "
            >
              Your Unique ID
            </h1>
            <p
              style="
                margin: 0;
                margin-top: 17px;
                font-size: 16px;
                font-weight: 500;
              "
            >
              Good {greeting},
            </p>
            <p
              style="
                margin: 0;
                margin-top: 17px;
                font-weight: 500;
                letter-spacing: 0.56px;
              "
            >
              Thank you for using
              <span style="font-weight: 600; color: #1f1f1f">legAily</span>. Use
              the following Unique ID to get your authenticated document. Do not
              share this ID with others, including legAily employees.
            </p>
            <p
              style="
                margin: 0;
                margin-top: 40px;
                font-size: 14px;
                font-weight: 600;
                letter-spacing: 4px;
                color: #ba3d4f;
              "
            >
              {unique_id}
            </p>
          </div>
        </div>

        <p
          style="
            max-width: 400px;
            margin: 0 auto;
            margin-top: 90px;
            text-align: center;
            font-weight: 500;
            color: #8c8c8c;
          "
        >
          Need help? Ask at
          <a
            href="mailto:odop@gmail.com"
            style="color: hsl(25, 95%, 53%); text-decoration: none"
            >legaily.hh.official@gmail.com</a
          >
          or visit our
          <a
            href=""
            target="_blank"
            style="color: hsl(25, 95%, 53%); text-decoration: none"
            >Help Center</a
          >
        </p>
      </main>

      <footer
        style="
          width: 100%;
          max-width: 490px;
          margin: 20px auto 0;
          text-align: center;
          border-top: 1px solid #e6ebf1;
        "
      >
        <p
          style="
            margin: 0;
            margin-top: 30px;
            font-size: 16px;
            font-weight: 600;
            color: #434343;
          "
        >
          legAily
        </p>
        <div style="margin: 0; margin-top: 16px">
          <a
            href=""
            target="_blank"
            style="display: inline-block; margin-left: 8px"
          >
            <img
              width="32px"
              alt="Instagram"
              src="https://th.bing.com/th/id/OIP.XjXq19McqTazqQR7UoR7EwHaHa?rs=1&pid=ImgDetMain"
          /></a>
          <a
            href=""
            target="_blank"
            style="display: inline-block; margin-left: 8px"
          >
            <img
              width="36px"
              alt="Twitter"
              src="https://www.citypng.com/public/uploads/preview/hd-orange-twitter-bird-logo-icon-png-701751694781492nzixctxxxz.png"
            />
          </a>
          <a
            href=""
            target="_blank"
            style="display: inline-block; margin-left: 8px"
          >
            <img
              width="36px"
              alt="Youtube"
              src="https://icones.pro/wp-content/uploads/2021/02/youtube-logo-icone-orange.png"
          /></a>
        </div>
        <p style="margin: 0; margin-top: 16px; color: #434343">
          Copyright © 2024 Company. All rights reserved.
        </p>
      </footer>
    </div>
  </body>
</html>
"""


def _send(to_address: str, subject: str, html: str) -> None:
    """Split out so tests can monkeypatch it and never open a real SMTP
    connection."""
    msg = MIMEMultipart("alternative")
    msg["From"] = f'"legAily" <{settings.email}>'
    msg["To"] = to_address
    msg["Subject"] = subject
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(settings.email, settings.email_password)
        server.sendmail(settings.email, to_address, msg.as_string())


def send_unique_id_email(recipient: str, unique_id: str) -> None:
    now = datetime.now()
    greeting = _greeting_for_hour(now.hour)
    # Matches Node's `toLocaleDateString("en-US", {weekday:"long", year:"numeric", month:"long", day:"numeric"})`
    date_str = now.strftime("%A, %B %d, %Y")
    html = _html_body(date_str, greeting, unique_id)
    _send(recipient, "Here is your Legal Document", html)
