const express = require('express');
const router = express.Router();
const { isAuthenticated, isAdmin } = require('../middleware/auth');
const User = require('../models/User');
const ActivityLog = require('../models/ActivityLog');

// Admin panel
router.get('/', isAuthenticated, isAdmin, async (req, res) => {
  try {
    const user = await User.findById(req.session.user.id);
    const users = await User.getAllUsers();
    const recentLogs = await ActivityLog.getAll(20);
    const db = require('../database/db');

    // Fetch user_settings for proxy/captcha status
    const settingsRows = await db.all('SELECT * FROM user_settings');
    const settingsMap = {};
    settingsRows.forEach(s => { settingsMap[s.user_id] = s; });

    // Merge settings into each user object
    const usersWithSettings = users.map(u => ({
      ...u,
      proxy_host: settingsMap[u.id] ? settingsMap[u.id].proxy_host : null,
      captcha_service: settingsMap[u.id] ? settingsMap[u.id].captcha_service : null
    }));

    res.render('admin/dashboard', {
      title: 'Admin Dashboard',
      user: user,
      users: usersWithSettings,
      recentLogs: recentLogs
    });
  } catch (error) {
    console.error('Admin dashboard error:', error);
    res.status(500).render('error', {
      title: 'Error',
      message: 'Error loading admin dashboard',
      error: {}
    });
  }
});

// Update user license status
router.post('/user/:id/license', isAuthenticated, isAdmin, async (req, res) => {
  try {
    const userId = req.params.id;
    const { status, expiry } = req.body;

    await User.updateLicenseStatus(userId, status, expiry);

    // Log the action
    await ActivityLog.create({
      user_id: req.session.user.id,
      action: 'update_license',
      details: `Updated license for user ID ${userId} to ${status}`,
      ip_address: req.ip
    });

    res.json({ success: true, message: 'License status updated' });
  } catch (error) {
    console.error('License update error:', error);
    res.status(500).json({ success: false, error: 'Error updating license' });
  }
});

// Get all users (API endpoint)
router.get('/users', isAuthenticated, isAdmin, async (req, res) => {
  try {
    const users = await User.getAllUsers();
    res.json({ success: true, users: users });
  } catch (error) {
    console.error('Get users error:', error);
    res.status(500).json({ success: false, error: 'Error fetching users' });
  }
});

// Update user status (new endpoint for admin panel)
router.post('/user/:id/status', isAuthenticated, isAdmin, async (req, res) => {
  try {
    const userId = req.params.id;
    const { status, expiry } = req.body;

    await User.updateLicenseStatus(userId, status, expiry);

    // Log the action
    await ActivityLog.create({ user_id: req.session.user.id, action: 'admin_update_status', details: `Updated user ${userId} status to ${status}` });

    res.json({ success: true, message: 'User status updated' });
  } catch (error) {
    console.error('Status update error:', error);
    res.status(500).json({ success: false, error: 'Error updating user status' });
  }
});

// View user logs
router.get('/user/:id/logs', isAuthenticated, isAdmin, async (req, res) => {
  try {
    const userId = req.params.id;
    const user = await User.findById(req.session.user.id);
    const targetUser = await User.findById(userId);
    const db = require('../database/db');
    const logs = await db.all(
      'SELECT * FROM delivery_block_logs WHERE user_id = ? ORDER BY timestamp DESC LIMIT 100',
      [userId]
    );

    res.render('logs', {
      title: `Logs for ${targetUser.email}`,
      user: user,
      logs: logs
    });
  } catch (error) {
    console.error('User logs error:', error);
    res.status(500).render('error', {
      title: 'Error',
      message: 'Error loading user logs',
      error: {}
    });
  }
});

// Create a new user (admin only)
router.post('/user/create', isAuthenticated, isAdmin, async (req, res) => {
  try {
    const { email, password, full_name, license_status, license_expiry } = req.body;

    if (!email || !password || !full_name) {
      return res.status(400).json({ success: false, error: 'Email, password, and name are required' });
    }

    const userId = await User.create({ email, password, full_name, role: 'user' });

    if (license_status && license_status !== 'inactive') {
      await User.updateLicenseStatus(userId, license_status, license_expiry || null);
    }

    await ActivityLog.create({ user_id: req.session.user.id, action: 'admin_create_user', details: `Created new user: ${email}` });

    res.json({ success: true, message: `User ${email} created successfully`, userId });
  } catch (error) {
    if (error.message && error.message.includes('UNIQUE')) {
      return res.status(400).json({ success: false, error: 'Email already exists' });
    }
    console.error('Create user error:', error);
    res.status(500).json({ success: false, error: 'Error creating user' });
  }
});

// Delete a user (admin only)
router.delete('/user/:id', isAuthenticated, isAdmin, async (req, res) => {
  try {
    const userId = parseInt(req.params.id);
    const db = require('../database/db');

    // Prevent deleting self
    if (userId === req.session.user.id) {
      return res.status(400).json({ success: false, error: 'Cannot delete your own account' });
    }

    await db.run('DELETE FROM users WHERE id = ?', [userId]);
    await ActivityLog.create({ user_id: req.session.user.id, action: 'admin_delete_user', details: `Deleted user ID: ${userId}` });

    res.json({ success: true, message: 'User deleted' });
  } catch (error) {
    console.error('Delete user error:', error);
    res.status(500).json({ success: false, error: 'Error deleting user' });
  }
});

module.exports = router;
