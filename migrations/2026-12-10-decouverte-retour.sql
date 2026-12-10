-- Retour arrière de 2026-12-10-decouverte.sql : supprime uniquement les 3 tables ajoutées.
-- Les fiches validées restent dans « boutiques » / « livraisons » (seules les preuves sont perdues).
drop table if exists public.preuves_livraison;
drop table if exists public.decouvertes;
drop table if exists public.lots_decouverte;
