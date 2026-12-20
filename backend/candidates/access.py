def can_view_cv(user, profile):
    """Qui peut télécharger le CV d'un candidat.

    Pour l'instant : le candidat lui-même et les administrateurs.
    Les recruteurs ayant reçu une candidature seront ajoutés avec l'app applications.
    """
    if not user or not user.is_authenticated:
        return False
    return profile.user_id == user.id or user.is_platform_admin