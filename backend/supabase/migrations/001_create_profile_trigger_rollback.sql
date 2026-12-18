-- Rollback: 001_create_profile_trigger_rollback.sql
-- Purpose: Remove the auth.users AFTER INSERT trigger and its trigger function.

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
DROP FUNCTION IF EXISTS public.handle_new_user();
