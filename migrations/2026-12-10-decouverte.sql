-- Yokalivré — découverte de boutiques : migration ADDITIVE.
-- Ne modifie aucune table existante (boutiques, livraisons, avis, propositions, journal) :
-- les fiches et la recherche publique ne voient aucune différence.
-- À exécuter une seule fois dans Supabase > SQL Editor. Retour arrière : migrations/2026-12-10-decouverte-retour.sql

create table if not exists public.lots_decouverte (
  id bigint generated always as identity primary key,
  cree_le timestamptz not null default now(),
  territoire_id integer not null check (territoire_id between 0 and 10),
  categorie text,
  langues text[] not null default '{fr,en}',
  statut text not null default 'en_attente' check (statut in ('en_attente','en_cours','termine','partiel','erreur')),
  message text,
  nb_requetes integer default 0,
  nb_resultats integer default 0,
  demarre_le timestamptz,
  fini_le timestamptz
);

create table if not exists public.decouvertes (
  id bigint generated always as identity primary key,
  cree_le timestamptz not null default now(),
  lot_id bigint references public.lots_decouverte(id) on delete set null,
  site text not null,
  hote text not null,
  nom text,
  boutique_id integer references public.boutiques(id) on delete set null,  -- rapprochement : fiche existante
  pays_expedition text,                                                    -- seulement si la boutique le documente
  territoire_id integer,
  categories text[] default '{}',
  -- { "0": {statut, preuve_url, extrait, verifie_le, restrictions[]}, "8": {...} }
  destinations jsonb not null default '{}',
  pages_lues text[] default '{}',
  incidents text[] default '{}',
  statut text not null default 'a_valider' check (statut in ('a_valider','valide','rejete')),
  traite_le timestamptz
);
create index if not exists decouvertes_statut on public.decouvertes (statut, cree_le desc);

-- Preuve conservée pour chaque destination validée (une ligne par boutique + territoire).
create table if not exists public.preuves_livraison (
  boutique_id integer not null references public.boutiques(id) on delete cascade,
  territoire_id integer not null,
  statut text not null,
  preuve_url text,
  extrait text,
  verifie_le date,
  restrictions text[] default '{}',
  primary key (boutique_id, territoire_id)
);

-- Sécurité : aucune politique pour le public. Seule la clé « service_role » (serveur) y accède.
alter table public.lots_decouverte enable row level security;
alter table public.decouvertes enable row level security;
alter table public.preuves_livraison enable row level security;
grant select, insert, update on public.lots_decouverte, public.decouvertes to service_role;
grant select, insert, update on public.preuves_livraison to service_role;
grant usage, select on all sequences in schema public to service_role;
