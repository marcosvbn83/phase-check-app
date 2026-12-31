-- Run once in Supabase: SQL Editor -> New query -> paste -> Run.
-- The app can only ADD reports. Nobody with the public key can read, change or delete them.
create table if not exists public.feedback (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  sym text not null check (char_length(sym) between 1 and 20),
  item text not null check (item in ('price', 'results', 'phase', 'valuation', 'logo', 'other')),
  note text check (char_length(note) <= 200),
  app text check (char_length(app) <= 20)
);
alter table public.feedback enable row level security;
drop policy if exists "app adds reports" on public.feedback;
create policy "app adds reports" on public.feedback for insert to anon with check (true);
-- No select, update or delete policy on purpose. The weekly job reads with the secret key.
