ALTER TABLE events
ADD COLUMN status text NOT NULL DEFAULT 'approved'
  CHECK (status IN ('pending', 'approved', 'rejected')),
ADD COLUMN submitted_by uuid REFERENCES auth.users(id) ON DELETE SET NULL;