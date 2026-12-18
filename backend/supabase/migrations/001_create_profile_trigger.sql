-- Migration: 001_create_profile_trigger.sql
-- Purpose: Automatically create a corresponding row in public.profiles whenever
--          a new user is inserted into auth.users by Supabase Auth.
--
-- Notes:
-- - Execute this script manually in the Supabase SQL Editor.
-- - Do NOT swallow errors in an EXCEPTION block: if profile creation fails,
--   the enclosing transaction must roll back so no orphaned auth.users row
--   is left behind.
-- - Role and is_active are always defaulted server-side ('student', true) and
--   never read from user-supplied metadata.
ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS email TEXT;
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
-- Lock down search_path for SECURITY DEFINER safety to prevent search_path hijacking.
SET search_path = public, pg_catalog
AS $$
DECLARE
    v_full_name TEXT;
    v_college   TEXT;
    v_grad_year_raw TEXT;
    v_grad_year INTEGER;
BEGIN
    -- Extract and trim text metadata; treat blank strings as NULL.
    v_full_name := NULLIF(BTRIM(NEW.raw_user_meta_data ->> 'full_name'), '');
    v_college := NULLIF(BTRIM(NEW.raw_user_meta_data ->> 'college'), '');

    -- Safely convert optional grad_year to INTEGER without failing on blank or
    -- non-numeric values.
    v_grad_year_raw := NULLIF(BTRIM(NEW.raw_user_meta_data ->> 'grad_year'), '');
    IF v_grad_year_raw IS NOT NULL AND v_grad_year_raw ~ '^-?[0-9]+$' THEN
        v_grad_year := v_grad_year_raw::INTEGER;
    ELSE
        v_grad_year := NULL;
    END IF;

    -- Insert the student profile using the newly created auth.users UUID.
    -- ON CONFLICT (id) DO NOTHING prevents duplicate profile creation if the
    -- trigger is ever re-run for the same user ID.
    INSERT INTO public.profiles (
        id,
        email,
        full_name,
        college,
        grad_year,
        role,
        is_active,
        created_at
    )
    VALUES (
        NEW.id,
        NEW.email,
        v_full_name,
        v_college,
        v_grad_year,
        'student',
        TRUE,
        NOW()
    )
    ON CONFLICT (id) DO NOTHING;

    RETURN NEW;
END;
$$;

-- Re-create the trigger idempotently so this migration can be re-applied cleanly.
DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;

CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW
    EXECUTE FUNCTION public.handle_new_user();
