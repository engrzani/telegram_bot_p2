const nodemailer = require('nodemailer');

let transporter = null;

function getTransporter() {
  if (transporter) return transporter;
  if (!process.env.SMTP_HOST || !process.env.SMTP_USER) return null;
  transporter = nodemailer.createTransport({
    host: process.env.SMTP_HOST,
    port: parseInt(process.env.SMTP_PORT || '587'),
    secure: process.env.SMTP_SECURE === 'true',
    auth: {
      user: process.env.SMTP_USER,
      pass: process.env.SMTP_PASS
    }
  });
  return transporter;
}

async function sendEmail(to, subject, html) {
  const t = getTransporter();
  if (!t) {
    console.warn('[Notifier] SMTP not configured; email skipped');
    return false;
  }
  try {
    await t.sendMail({
      from: process.env.SMTP_FROM || process.env.SMTP_USER,
      to, subject, html
    });
    return true;
  } catch (err) {
    console.error('[Notifier] Email send error:', err.message);
    return false;
  }
}

async function sendTelegram(botToken, chatId, text) {
  if (!botToken || !chatId) return false;
  try {
    const axios = require('axios');
    const url = `https://api.telegram.org/bot${botToken}/sendMessage`;
    const r = await axios.post(url, { chat_id: chatId, text, parse_mode: 'HTML' }, { timeout: 10000 });
    return r.data && r.data.ok;
  } catch (err) {
    console.error('[Notifier] Telegram send error:', err.message);
    return false;
  }
}

module.exports = { sendEmail, sendTelegram };
