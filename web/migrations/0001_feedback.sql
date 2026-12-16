-- Answers to "Was this page useful?" (#132). No names, addresses, IP addresses or times: the day is
-- enough to group answers, and it makes one reader harder to pick out.
CREATE TABLE feedback (
  id INTEGER PRIMARY KEY,
  day TEXT NOT NULL,
  page TEXT NOT NULL,
  useful INTEGER NOT NULL CHECK (useful IN (0, 1)),
  comment TEXT
);
CREATE INDEX feedback_day ON feedback (day);
