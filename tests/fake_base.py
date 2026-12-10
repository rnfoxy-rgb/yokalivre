"""Base de test locale : même interface que demandes.Base (get / post / patch), en mémoire.
Aucune donnée ne part vers Supabase."""
import itertools


class FakeBase:
    def __init__(self, tables=None):
        self.t = {k: [dict(r) for r in v] for k, v in (tables or {}).items()}
        self.ids = itertools.count(1)

    def _filtre(self, rows, params):
        for k, v in params.items():
            if k in ("select", "order", "limit"):
                continue
            if isinstance(v, str) and v.startswith("eq."):
                val = v[3:]
                rows = [r for r in rows if str(r.get(k)) == val]
        lim = params.get("limit")
        return rows[: int(lim)] if lim else rows

    def get(self, table, **params):
        return [dict(r) for r in self._filtre(self.t.get(table, []), params)]

    def post(self, table, donnees, rendre=True):
        lignes = donnees if isinstance(donnees, list) else [donnees]
        out = []
        for l in lignes:
            l = dict(l)
            l.setdefault("id", next(self.ids))
            self.t.setdefault(table, []).append(l)
            out.append(dict(l))
        return out if rendre else None

    def patch(self, table, filtre, donnees):
        for r in self._filtre(self.t.get(table, []), filtre):
            r.update(donnees)
