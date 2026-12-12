const nl = {
  app: { name: "Boekhouding", disclaimer: "Deze applicatie ondersteunt uw boekhouding maar is geen fiscaal advies. Controleer btw-tarieven en -regels altijd bij de Belastingdienst." },
  common: {
    save: "Opslaan", cancel: "Annuleren", close: "Sluiten", edit: "Bewerken", loading: "Laden…", yes: "Ja", no: "Nee",
    actions: "Acties", search: "Zoeken", previous: "Vorige", next: "Volgende", required: "Dit veld is verplicht.",
    invalidEmail: "Voer een geldig e-mailadres in.", confirm: "Bevestigen", none: "—", page: "Pagina {{page}} van {{pages}}",
    error: "Er is iets misgegaan.",
  },
  nav: { dashboard: "Dashboard", users: "Gebruikers", audit: "Auditlog", profile: "Mijn account", logout: "Uitloggen", menu: "Menu", theme: "Donker/licht thema" },
  roles: { admin: "Beheerder", boekhouder: "Boekhouder", medewerker: "Medewerker", alleen_lezen: "Alleen-lezen" },
  login: {
    title: "Inloggen", email: "E-mailadres", password: "Wachtwoord", submit: "Inloggen", forgot: "Wachtwoord vergeten?",
    totp: "Code uit authenticator-app", totpHint: "Voer de 6-cijferige code uit uw authenticator-app in.",
  },
  password: {
    changeTitle: "Wachtwoord wijzigen", forcedHint: "U moet uw wachtwoord wijzigen voordat u verder kunt.",
    current: "Huidig wachtwoord", new: "Nieuw wachtwoord", repeat: "Herhaal nieuw wachtwoord",
    mismatch: "De wachtwoorden komen niet overeen.", rules: "Minimaal 12 tekens, met letters en cijfers.",
    tooShort: "Het wachtwoord moet minimaal 12 tekens lang zijn.", needsMix: "Het wachtwoord moet letters en cijfers bevatten.",
    forgotTitle: "Wachtwoord vergeten", forgotHint: "Vul uw e-mailadres in. U ontvangt een link om een nieuw wachtwoord in te stellen.",
    sendLink: "Herstellink versturen", resetTitle: "Nieuw wachtwoord instellen", backToLogin: "Terug naar inloggen",
  },
  dashboard: { welcome: "Welkom, {{name}}", phaseNote: "Facturen, btw en rapportages volgen in de volgende fases." },
  users: {
    title: "Gebruikers", new: "Nieuwe gebruiker", name: "Naam", email: "E-mailadres", role: "Rol", status: "Status",
    active: "Actief", inactive: "Gedeactiveerd", locked: "Geblokkeerd", lastLogin: "Laatste login", twofa: "2FA",
    tempPassword: "Tijdelijk wachtwoord", tempHint: "De gebruiker moet dit bij de eerste login wijzigen.",
    deactivate: "Deactiveren", activate: "Activeren", reset: "Wachtwoord resetten", unlock: "Deblokkeren",
    resetTotp: "Ook tweestapsverificatie resetten", editTitle: "Gebruiker bewerken",
    deactivateConfirm: "Weet u zeker dat u {{email}} wilt deactiveren? De gebruiker wordt direct uitgelogd. Gebruikers worden nooit verwijderd, omdat ze in de audittrail voorkomen.",
  },
  audit: {
    title: "Auditlog", hint: "Het auditlog kan alleen worden ingezien, niet gewijzigd.", when: "Tijdstip", user: "Gebruiker",
    action: "Actie", entity: "Object", details: "Wijziging", old: "Oud", new: "Nieuw", filterEntity: "Objecttype", filterAction: "Actie",
    from: "Vanaf", to: "Tot en met", all: "Alle", system: "Systeem",
    actions: {
      create: "Aangemaakt", update: "Gewijzigd", delete: "Verwijderd", finalize: "Definitief gemaakt", deactivate: "Gedeactiveerd",
      login: "Ingelogd", logout: "Uitgelogd", login_failed: "Mislukte login", password_change: "Wachtwoord gewijzigd",
      password_reset: "Wachtwoord hersteld", password_reset_requested: "Herstel aangevraagd",
      password_reset_by_admin: "Wachtwoord gereset door beheerder", totp_enable: "2FA aangezet", totp_disable: "2FA uitgezet", unlock: "Gedeblokkeerd",
    },
  },
  profile: {
    title: "Mijn account", twofaTitle: "Tweestapsverificatie (2FA)", twofaOn: "Tweestapsverificatie is ingeschakeld.",
    twofaOff: "Beveilig uw account met een code uit een authenticator-app.", enable: "2FA inschakelen", disable: "2FA uitschakelen",
    scan: "Scan deze QR-code met uw authenticator-app, of voer de sleutel handmatig in:", code: "Verificatiecode",
    confirmPassword: "Bevestig met uw wachtwoord",
  },
};
export default nl;
export type Messages = typeof nl;
