#!/usr/bin/env python3
"""
Petit outil graphique pour supprimer un utilisateur BLOXED.

Par defaut, le programme modifie users.json dans ce dossier.
Tu peux aussi entrer l'URL d'un site BLOXED et supprimer via son API.
"""

import json
from pathlib import Path
from tkinter import Tk, Frame, Label, Button, Entry, Listbox, Scrollbar, StringVar, Radiobutton, messagebox, END, RIGHT, Y, BOTH, LEFT, X
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "users.json"
WATCH_HISTORY_FILE = BASE_DIR / "watch_history.json"


def load_json(path, fallback):
    if not path.exists():
        return fallback
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def save_json(path, data):
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def local_load_users():
    return load_json(USERS_FILE, [])


def local_delete_user(user_id):
    users = local_load_users()
    user = next((item for item in users if int(item.get("id", -1)) == user_id), None)
    if not user:
        raise ValueError("Utilisateur introuvable.")
    if user.get("protected") or user.get("is_admin") or str(user.get("name", "")).lower() == "admin":
        raise ValueError("Impossible de supprimer le profil admin.")
    if len(users) <= 1:
        raise ValueError("Impossible de supprimer le dernier profil.")

    users = [item for item in users if int(item.get("id", -1)) != user_id]
    save_json(USERS_FILE, users)

    history = load_json(WATCH_HISTORY_FILE, [])
    history = [item for item in history if int(item.get("user_id", -1)) != user_id]
    save_json(WATCH_HISTORY_FILE, history)


def api_request(site_url, admin_password, method, path, body=None):
    if not site_url.strip():
        raise ValueError("URL du site obligatoire.")
    if not admin_password:
        raise ValueError("Mot de passe admin obligatoire pour l'API.")

    base = site_url.strip().rstrip("/") + "/"
    url = urljoin(base, path.lstrip("/"))
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Admin-Password": admin_password,
    }
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
            detail = parsed.get("error") or parsed.get("message") or detail
        except Exception:
            pass
        raise RuntimeError(f"Erreur API {error.code}: {detail}") from error


def api_load_users(site_url, admin_password):
    return api_request(site_url, admin_password, "GET", "/api/admin/users") or []


def api_delete_user(site_url, admin_password, user_id):
    return api_request(site_url, admin_password, "DELETE", f"/api/users/{user_id}")


class DeleteUserApp:
    def __init__(self, root):
        self.root = root
        self.root.title("BLOXED - Supprimer un utilisateur")
        self.root.geometry("620x500")
        self.source = StringVar(value="local")
        self.site_url = StringVar(value="https://")
        self.admin_password = StringVar(value="")
        self.users = []

        top = Frame(root, padx=14, pady=12)
        top.pack(fill=X)

        Label(top, text="Supprimer un utilisateur", font=("Arial", 16, "bold")).pack(anchor="w")
        Label(top, text="Selectionne un profil, puis clique sur Supprimer.", fg="#555").pack(anchor="w", pady=(4, 0))

        source_frame = Frame(root, padx=14)
        source_frame.pack(fill=X)
        Radiobutton(source_frame, text="users.json local", variable=self.source, value="local", command=self.refresh).pack(side=LEFT)
        Radiobutton(source_frame, text="API du site", variable=self.source, value="api", command=self.refresh).pack(side=LEFT, padx=(14, 0))

        api_frame = Frame(root, padx=14)
        api_frame.pack(fill=X, pady=(10, 0))
        Label(api_frame, text="URL du site").pack(anchor="w")
        Entry(api_frame, textvariable=self.site_url).pack(fill=X, pady=(2, 8))
        Label(api_frame, text="Mot de passe admin").pack(anchor="w")
        Entry(api_frame, textvariable=self.admin_password, show="*").pack(fill=X, pady=(2, 0))

        list_frame = Frame(root, padx=14, pady=10)
        list_frame.pack(fill=BOTH, expand=True)

        self.listbox = Listbox(list_frame, height=12)
        self.listbox.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar = Scrollbar(list_frame, command=self.listbox.yview)
        scrollbar.pack(side=RIGHT, fill=Y)
        self.listbox.config(yscrollcommand=scrollbar.set)

        button_frame = Frame(root, padx=14, pady=12)
        button_frame.pack(fill=X)
        Button(button_frame, text="Actualiser", command=self.refresh).pack(side=LEFT)
        Button(button_frame, text="Supprimer", command=self.delete_selected, bg="#b20710", fg="white").pack(side=RIGHT)

        self.status = Label(root, text="", anchor="w", padx=14, fg="#555")
        self.status.pack(fill=X, pady=(0, 10))

        self.refresh()

    def set_status(self, text):
        self.status.config(text=text)

    def refresh(self):
        try:
            self.users = (
                api_load_users(self.site_url.get(), self.admin_password.get())
                if self.source.get() == "api"
                else local_load_users()
            )
            self.listbox.delete(0, END)
            for user in self.users:
                flags = []
                if user.get("is_admin") or user.get("protected"):
                    flags.append("protege")
                label = f"ID {user.get('id')} - {user.get('name') or user.get('username') or 'Sans nom'}"
                if flags:
                    label += f" ({', '.join(flags)})"
                self.listbox.insert(END, label)
            self.set_status(f"{len(self.users)} utilisateur(s) charge(s).")
        except Exception as error:
            self.users = []
            self.listbox.delete(0, END)
            self.set_status(str(error))
            messagebox.showerror("Erreur", str(error))

    def selected_user(self):
        selected = self.listbox.curselection()
        if not selected:
            return None
        return self.users[selected[0]]

    def delete_selected(self):
        user = self.selected_user()
        if not user:
            messagebox.showwarning("Selection", "Selectionne un utilisateur a supprimer.")
            return

        user_id = int(user.get("id"))
        name = user.get("name") or user.get("username") or f"ID {user_id}"
        if not messagebox.askyesno("Confirmer", f"Supprimer le profil \"{name}\" ?"):
            return

        try:
            if self.source.get() == "api":
                api_delete_user(self.site_url.get(), self.admin_password.get(), user_id)
            else:
                local_delete_user(user_id)
            self.refresh()
            messagebox.showinfo("Termine", f"Profil \"{name}\" supprime.")
        except Exception as error:
            messagebox.showerror("Erreur", str(error))


if __name__ == "__main__":
    root = Tk()
    DeleteUserApp(root)
    root.mainloop()

