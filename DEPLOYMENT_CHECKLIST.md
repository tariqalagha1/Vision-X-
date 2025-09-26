# HexStrike AI Deployment Checklist

## Pre-Deployment Requirements

### 1. Environment Variables Configuration

Before deploying to production, ensure the following environment variables are properly configured in `.env.production`:

#### Critical Security Variables (MUST BE CHANGED)
- [ ] `SUPABASE_SERVICE_ROLE_KEY` - Set your actual Supabase service role key
- [ ] `DATABASE_URL` - Replace `YOUR_ACTUAL_PASSWORD` with your Supabase database password
- [ ] `JWT_SECRET_KEY` - Generate a secure 32+ character secret key
- [ ] `SECRET_KEY` - Generate a secure 32+ character Flask secret key
- [ ] `REDIS_PASSWORD` - Set a strong Redis password
- [ ] `REDIS_URL` - Update with your production Redis instance details

#### SSL Configuration
- [ ] `SSL_CERT_PATH` - Path to your SSL certificate
- [ ] `SSL_KEY_PATH` - Path to your SSL private key
- [ ] Verify SSL certificates are valid and not expired

#### Database Configuration
- [ ] Verify Supabase connection is working
- [ ] Run database migrations
- [ ] Test database connectivity
- [ ] Verify all required tables exist

#### Redis Configuration
- [ ] Set up production Redis instance
- [ ] Configure Redis authentication
- [ ] Test Redis connectivity

### 2. Security Hardening

- [ ] Change all default passwords
- [ ] Enable HTTPS/SSL
- [ ] Configure proper CORS settings
- [ ] Set secure session cookies
- [ ] Enable rate limiting
- [ ] Configure proper logging
- [ ] Set up monitoring and alerting

### 3. Application Configuration

- [ ] Set `FLASK_ENV=production`
- [ ] Set `FLASK_DEBUG=false`
- [ ] Set `DEBUG=false`
- [ ] Configure proper worker settings
- [ ] Set appropriate timeouts

### 4. Infrastructure

- [ ] Set up load balancer (if needed)
- [ ] Configure reverse proxy (Nginx)
- [ ] Set up monitoring (health checks)
- [ ] Configure backup strategy
- [ ] Set up log aggregation

### 5. Testing

- [ ] Run all unit tests
- [ ] Test all API endpoints
- [ ] Verify authentication flows
- [ ] Test database operations
- [ ] Verify file uploads/downloads
- [ ] Test error handling

### 6. Deployment Steps

1. [ ] Create backup of current system
2. [ ] Copy `.env.production` to `.env` on production server
3. [ ] Install dependencies: `pip install -r requirements.txt`
4. [ ] Run database migrations: `python -m alembic upgrade head`
5. [ ] Start the application: `python chat_box_server.py --port 8888`
6. [ ] Verify all services are running
7. [ ] Test critical functionality
8. [ ] Monitor logs for errors

### 7. Post-Deployment

- [ ] Monitor application performance
- [ ] Check error logs
- [ ] Verify all integrations are working
- [ ] Test user authentication
- [ ] Verify database operations
- [ ] Check backup processes

## Security Notes

⚠️ **NEVER commit production secrets to version control**
⚠️ **Always use HTTPS in production**
⚠️ **Regularly rotate secrets and passwords**
⚠️ **Monitor for security vulnerabilities**
⚠️ **Keep dependencies updated**

## Emergency Contacts

- Database Admin: [Contact Info]
- DevOps Team: [Contact Info]
- Security Team: [Contact Info]

## Rollback Plan

If deployment fails:
1. Stop the new application
2. Restore from backup created in step 1
3. Verify old system is working
4. Investigate and fix issues
5. Retry deployment

---

**Last Updated:** $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
**Deployment Version:** v1.0.0