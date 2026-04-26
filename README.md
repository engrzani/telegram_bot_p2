# Amazon Flex Bot - Multi-User Auto-Accept System

A complete multi-user system that monitors **Amazon Flex** for available delivery blocks and auto-accepts (then immediately cancels) blocks that meet each user's criteria. Each user gets an isolated bot instance with their own credentials, proxy, CAPTCHA solver, and notification settings — all controlled through a web dashboard.

> ⚠️ **REQUIRED:** Amazon Flex (`flex.amazon.com`) is geo-restricted to the United States. **A USA VPN must be running** before starting any bot — using a non-US VPN or no VPN will cause the Amazon account to be flagged.

## 🎯 What's Included (All 3 Milestones)

### ✅ Milestone 1 — Foundation (100%)
- Mobile-responsive web dashboard (Express + EJS)
- User authentication (bcrypt + sessions)
- Admin panel with user create / delete / activate / pause / expire
- License system: `active` / `inactive` / `expired` with expiry date
- Per-user activity logging
- SQLite database (auto-creates tables on first run)

### ✅ Milestone 2 — Core Bot (100%)
- Python + Flask bot service (port 5000)
- **Real Playwright Chrome** automation against `flex.amazon.com`
- Multi-user `BotManager` — each user runs in an isolated async thread
- Amazon Flex login with human-like typing delays
- 2FA / OTP wait window (90 s for manual approval on phone)
- Block scraping with multiple selector fallbacks
- **Reserve → cancel → 15-min cooldown** flow (per client requirement)
- Per-user proxy support (HTTP)
- CAPTCHA auto-solve via **2Captcha** or **Anti-Captcha**
- **Telegram** notifications + **Email (SMTP)** notifications
- Min-block-value filter, auto-accept toggle
- Structured block logs (block_id, pickup, delivery, payout)
- Anti-detection: webdriver flag removed, real UA, randomized delays

### ✅ Milestone 3 — Delivery & Polish (100%)
- Auto database migrations on every server startup
- Admin user-management UI (modal create form, delete button)
- Real proxy / CAPTCHA status displayed in admin panel
- Notification trigger pipeline (block_accepted, login_failed, 2fa_required, license_expired)
- `.env.example` documenting every configurable value
- Complete docs: `FINAL_DELIVERY.md`, `SETUP.md`, `TESTING_GUIDE.md`, `BYPASS_METHOD_DETAILS.md`

See [FINAL_DELIVERY.md](FINAL_DELIVERY.md) for the full feature checklist.

## 🚀 Quick Start

### Prerequisites
- **Node.js 16+** and **npm**
- **Python 3.10+** and **pip**
- **A USA VPN** active before starting the bot

### Installation

```bash
# 1. Install Node.js dependencies
cd c:\telegram_bot_p2
npm install

# 2. Install Python bot dependencies
cd bot
pip install -r requirements.txt
playwright install chromium
cd ..

# 3. Configure environment
copy .env.example .env
# Edit .env to set SESSION_SECRET, ADMIN_EMAIL/PASSWORD,
# (optional) SMTP_* for email notifications
```

### Running the System

Open **two terminals**:

**Terminal 1 — Node.js Dashboard (port 3000):**
```bash
node server.js
```

**Terminal 2 — Python Bot Service (port 5000):**
```bash
cd bot
python main_simple.py
```

Then open <http://localhost:3000> and log in.

### Default accounts
| Email | Password | Role |
|-------|----------|------|
| `admin@example.com` | `admin123` | Admin |
| `demo@example.com`  | `demo123`  | User  |

## 🖱️ User Workflow

1. Log in to the dashboard.
2. Open **Profile → Bot Settings** and enter your Amazon Flex email + password.
3. Open **Profile → Proxy & CAPTCHA** and (optionally) configure a US-based proxy, a 2Captcha/Anti-Captcha API key, and a Telegram chat ID for alerts.
4. Open **Profile → Notifications** and toggle Email / Telegram alerts.
5. **Turn on a USA VPN.**
6. Click **▶ Start Bot** on the dashboard. A real Chrome window will open and log into Flex.
7. The bot scans for blocks every 4-10 s. When a block ≥ your minimum value appears and Auto-Accept is ON:
   - It clicks Accept,
   - Navigates to the schedule page and **cancels the reserved block**,
   - Sleeps for **15 minutes** before scanning again,
   - Sends Telegram + Email notification (if enabled).

## 🛡️ Anti-Flagging Rules (Built In)

- USA VPN warning shown in console + docs.
- Bot **always cancels** the reserved block to avoid commitment to a real shift.
- Bot **waits 15 minutes** after each reservation before resuming (configurable via `COOLDOWN_MIN`).
- Human-like typing delays (60-130 ms per key) and random sleeps (1-3 s).
- Webdriver fingerprint masked (`navigator.webdriver = undefined`).
- Real Chrome user-agent + `America/New_York` timezone + `en-US` locale.

## 📋 Milestone 1 - Prototype (Current)

✅ **Completed Features:**
- Mobile-friendly responsive dashboard
- User authentication system (login/logout)
- License status management (active/inactive/expired)
- Basic activity logging per user
- Admin panel for user management
- Multi-user support with role-based access

## 🚀 Quick Start

### Prerequisites

- Node.js (v16 or higher)
- npm or yarn

### Installation

1. **Clone or download the project:**
   ```bash
   cd c:\telegram_bot_p2
   ```

2. **Install dependencies:**
   ```bash
   npm install
   ```

3. **Create environment file:**
   ```bash
   copy .env.example .env
   ```
   
   Edit `.env` and update:
   - `JWT_SECRET` - Change to a secure random string
   - `SESSION_SECRET` - Change to a secure random string
   - `ADMIN_EMAIL` and `ADMIN_PASSWORD` - Set your admin credentials

4. **Initialize the database:**
   ```bash
   npm run init-db
   ```
   
   This creates:
   - SQLite database with all required tables
   - Admin user (check console output for credentials)
   - Demo user (demo@example.com / demo123)

5. **Start the server:**
   ```bash
   npm start
   ```
   
   For development with auto-reload:
   ```bash
   npm run dev
   ```

6. **Access the application:**
   - Open browser: `http://localhost:3000`
   - Login with admin credentials or demo account

## 👥 Default Accounts

### Admin Account
- **Email:** admin@example.com (or from .env)
- **Password:** admin123 (or from .env)
- **Features:** Full system access, user management

### Demo User Account
- **Email:** demo@example.com
- **Password:** demo123
- **License:** Active (30 days trial)

## 📱 Features (Milestone 1)

### User Features
- ✅ Secure login/logout
- ✅ Dashboard overview with stats
- ✅ License status display
- ✅ Activity logs viewer
- ✅ Profile page
- ✅ Mobile-responsive design

### Admin Features
- ✅ Admin dashboard
- ✅ View all users
- ✅ Manage license status (activate/deactivate/expire)
- ✅ Set license expiry dates
- ✅ View system-wide activity logs
- ✅ User statistics

### License Management
- **Active:** Full access to all features
- **Inactive:** Account exists but monitoring paused
- **Expired:** License has expired, monitoring paused

## 🗂️ Project Structure

```
telegram_bot_p2/
├── database/
│   ├── db.js                 # Database connection
│   └── delivery_monitor.db   # SQLite database (auto-created)
├── middleware/
│   └── auth.js              # Authentication middleware
├── models/
│   ├── User.js              # User model
│   └── ActivityLog.js       # Activity log model
├── public/
│   ├── css/
│   │   └── style.css        # Custom styles
│   └── js/
│       └── script.js        # Client-side scripts
├── routes/
│   ├── auth.js              # Authentication routes
│   ├── dashboard.js         # Dashboard routes
│   └── admin.js             # Admin routes
├── scripts/
│   └── initDatabase.js      # Database initialization
├── views/
│   ├── admin/
│   │   └── dashboard.ejs    # Admin dashboard
│   ├── dashboard.ejs        # User dashboard
│   ├── error.ejs            # Error page
│   ├── layout.ejs           # Main layout
│   ├── license-expired.ejs  # License expired page
│   ├── login.ejs            # Login page
│   ├── logs.ejs             # Activity logs
│   └── profile.ejs          # User profile
├── .env                     # Environment variables
├── .env.example             # Environment template
├── .gitignore              # Git ignore rules
├── package.json            # Dependencies
├── server.js               # Main server file
└── README.md               # This file
```

## 🔐 Database Schema

### Users Table
- `id` - Primary key
- `email` - Unique email address
- `password` - Hashed password
- `full_name` - User's full name
- `role` - 'admin' or 'user'
- `license_status` - 'active', 'inactive', or 'expired'
- `license_expiry` - Expiration date
- `created_at` - Account creation timestamp
- `updated_at` - Last update timestamp

### Activity Logs Table
- `id` - Primary key
- `user_id` - Foreign key to users
- `action` - Type of action
- `details` - Action details
- `ip_address` - User's IP
- `timestamp` - When action occurred

### Delivery Blocks Table (Ready for Milestone 2)
- `id` - Primary key
- `user_id` - Foreign key to users
- `block_id` - Delivery block identifier
- `block_time` - Scheduled time
- `location` - Delivery location
- `payout` - Payment amount
- `status` - 'detected', 'accepted', etc.
- `created_at` - Detection timestamp

### User Settings Table (Ready for Milestone 2)
- Proxy configuration
- CAPTCHA service settings
- Notification preferences
- Auto-accept rules

## 🔧 API Endpoints

### Authentication
- `GET /auth/login` - Login page
- `POST /auth/login` - Process login
- `GET /auth/logout` - Logout

### Dashboard
- `GET /dashboard` - User dashboard
- `GET /dashboard/logs` - Activity logs
- `GET /dashboard/profile` - User profile

### Admin (Admin Only)
- `GET /admin` - Admin dashboard
- `POST /admin/user/:id/license` - Update user license
- `GET /admin/users` - Get all users (API)

## 🎨 Technologies Used

- **Backend:** Node.js, Express.js
- **Database:** SQLite3
- **Authentication:** bcryptjs, express-session, JWT
- **View Engine:** EJS
- **Frontend:** Bootstrap 5, Bootstrap Icons
- **Security:** Helmet, express-validator

## 📊 Upcoming Milestones

### Milestone 2 - Core System
- [ ] Delivery block monitoring engine
- [ ] Per-user session handling
- [ ] Proxy configuration (per user)
- [ ] CAPTCHA integration (2Captcha/Anti-Captcha)
- [ ] Telegram notifications
- [ ] Email notifications
- [ ] Auto-accept rules engine
- [ ] Enhanced logging

### Milestone 3 - Final Delivery
- [ ] Full system testing
- [ ] Performance optimization
- [ ] Enhanced admin controls
- [ ] Detailed deployment guide
- [ ] Production hardening
- [ ] Complete documentation

## 🛠️ Development

### Running in Development Mode
```bash
npm run dev
```
This uses `nodemon` for auto-restart on file changes.

### Database Management

**Reset database:**
```bash
# Delete the database file
del database\delivery_monitor.db

# Reinitialize
npm run init-db
```

**Backup database:**
```bash
copy database\delivery_monitor.db database\backup_YYYYMMDD.db
```

## 🔒 Security Features

- Password hashing with bcrypt
- Session-based authentication
- CSRF protection ready
- SQL injection prevention
- XSS protection via Helmet
- Input validation
- Role-based access control

## 📝 Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `PORT` | Server port | 3000 |
| `NODE_ENV` | Environment | development |
| `JWT_SECRET` | JWT signing key | (change this!) |
| `SESSION_SECRET` | Session key | (change this!) |
| `DB_PATH` | Database location | ./database/delivery_monitor.db |
| `ADMIN_EMAIL` | Admin email | admin@example.com |
| `ADMIN_PASSWORD` | Admin password | admin123 |

## 🐛 Troubleshooting

### Port already in use
```bash
# Change PORT in .env file
PORT=3001
```

### Database locked
```bash
# Close all connections and restart server
# Or delete .db-journal file
```

### Cannot login
- Ensure database is initialized: `npm run init-db`
- Check credentials in console output
- Clear browser cookies

## 📱 Mobile Access

The dashboard is fully responsive and works on:
- ✅ Mobile phones (iOS/Android)
- ✅ Tablets
- ✅ Desktop browsers
- ✅ Different screen sizes

## 🤝 Support

For issues or questions about Milestone 1:
1. Check this README
2. Review console logs
3. Check browser console for errors
4. Verify database initialization

## 📄 License

This is a proprietary system developed for delivery block monitoring. All rights reserved.

## ✅ Milestone 1 Completion Checklist

- [x] Project setup and dependencies
- [x] Database schema design
- [x] User authentication system
- [x] Mobile-friendly dashboard UI
- [x] License status management
- [x] Basic activity logging
- [x] Admin panel
- [x] User profile pages
- [x] Responsive design
- [x] Setup documentation

---

**Next Steps:** After Milestone 1 approval, we will proceed with Milestone 2 implementation (Core monitoring system, proxies, CAPTCHA, notifications).
