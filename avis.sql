-- Table des avis des clients (Yokalivré)
-- À exécuter une fois dans Supabase > SQL Editor.
create table if not exists public.avis (
  id bigint generated always as identity primary key,
  boutique_id integer not null references public.boutiques(id) on delete cascade,
  territoire_id integer,
  recu text not null check (recu in ('oui','pas_encore','non')),
  delai_jours integer check (delai_jours between 1 and 365),
  note integer check (note between 1 and 5),
  commentaire text check (char_length(commentaire) <= 500),
  cree_le timestamptz not null default now(),
  valide boolean not null default false
);
alter table public.avis enable row level security;
-- Tout le monde peut envoyer un avis, toujours « non validé » au départ.
create policy "envoyer un avis" on public.avis for insert to anon
  with check (valide = false);
-- Tout le monde ne lit que les avis validés.
create policy "lire les avis valides" on public.avis for select to anon
  using (valide = true);
create index if not exists avis_boutique on public.avis (boutique_id) where valide;
