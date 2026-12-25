-- Le tabelle della prima versione messa online (commit 7e906ae). Le usa solo prove_persone.py: controlla che un
-- database nato così arrivi alla versione di adesso senza perdere niente. Non va aggiornato: più è vecchio,
-- più la prova vale.

CREATE TABLE IF NOT EXISTS utenti (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    soprannome TEXT NOT NULL,
    nascita TEXT NOT NULL,
    livello TEXT NOT NULL,
    anno TEXT NOT NULL,
    fuso TEXT NOT NULL,
    codice_amico TEXT UNIQUE NOT NULL,
    obiettivo_minuti INTEGER NOT NULL DEFAULT 30,
    avatar TEXT NOT NULL DEFAULT '{}',
    banner TEXT NOT NULL DEFAULT '',
    preferenze TEXT NOT NULL DEFAULT '{}',
    monete INTEGER NOT NULL DEFAULT 0,
    obiettivi_giorni TEXT NOT NULL DEFAULT '{}',
    pescate_senza_raro INTEGER NOT NULL DEFAULT 0,
    giorno_pesca_gratis TEXT NOT NULL DEFAULT '',
    ultimo_segno TEXT NOT NULL DEFAULT '',
    nome_da_cambiare INTEGER NOT NULL DEFAULT 0,
    nomi_vietati INTEGER NOT NULL DEFAULT 0,
    giudice INTEGER NOT NULL DEFAULT 0,
    creato TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accessi (
    impronta TEXT PRIMARY KEY,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    scade TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tentativi_accesso (
    email TEXT NOT NULL,
    rete TEXT NOT NULL,
    quando TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS posseduti (
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    id_oggetto TEXT NOT NULL,
    avuto TEXT NOT NULL,
    PRIMARY KEY (id_utente, id_oggetto)
);
CREATE TABLE IF NOT EXISTS banner_caricati (
    id_utente TEXT PRIMARY KEY REFERENCES utenti(id) ON DELETE CASCADE,
    immagine TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS corsi (
    id TEXT PRIMARY KEY,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    nome TEXT NOT NULL,
    materia TEXT NOT NULL,
    tipo TEXT NOT NULL,
    data_esame TEXT,
    creato TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS amicizie (
    primo TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    secondo TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    stato TEXT NOT NULL,
    chiesta_da TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    creata TEXT NOT NULL,
    obiettivi_giorni TEXT NOT NULL DEFAULT '{}',
    giorni_proposti INTEGER NOT NULL DEFAULT 0,
    proposti_da TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (primo, secondo)
);
CREATE TABLE IF NOT EXISTS gruppi (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    codice TEXT UNIQUE NOT NULL,
    mascotte TEXT NOT NULL,
    luogo TEXT NOT NULL DEFAULT '',
    mese_luogo TEXT NOT NULL DEFAULT '',
    foto TEXT NOT NULL DEFAULT '',
    creatore TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    creato TEXT NOT NULL,
    obiettivi_giorni TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS foto_gruppi (
    id_gruppo TEXT PRIMARY KEY REFERENCES gruppi(id) ON DELETE CASCADE,
    immagine TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS membri_gruppo (
    id_gruppo TEXT NOT NULL REFERENCES gruppi(id) ON DELETE CASCADE,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    stato TEXT NOT NULL,
    entrato TEXT NOT NULL DEFAULT '',
    amministratore_dal TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (id_gruppo, id_utente)
);
CREATE TABLE IF NOT EXISTS blocchi (
    da TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    a TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    PRIMARY KEY (da, a)
);
CREATE TABLE IF NOT EXISTS segnalazioni (
    id TEXT PRIMARY KEY,
    da TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    a TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    motivo TEXT NOT NULL,
    creata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS uso_giornaliero (
    giorno TEXT NOT NULL,
    chi TEXT NOT NULL,
    funzione TEXT NOT NULL,
    usati INTEGER NOT NULL,
    PRIMARY KEY (giorno, chi, funzione)
);
CREATE TABLE IF NOT EXISTS prove_ospiti (
    rete TEXT NOT NULL,
    funzione TEXT NOT NULL,
    quando TEXT NOT NULL,
    PRIMARY KEY (rete, funzione)
);
CREATE TABLE IF NOT EXISTS reti_controllate (
    rete TEXT PRIMARY KEY,
    proxy INTEGER NOT NULL,
    quando TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aule (
    id TEXT PRIMARY KEY,
    tipo TEXT NOT NULL,
    chiave TEXT UNIQUE NOT NULL,
    id_gruppo TEXT REFERENCES gruppi(id) ON DELETE CASCADE,
    fuso TEXT NOT NULL,
    luogo TEXT NOT NULL DEFAULT '',
    ultima_volta TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS persone_aula (
    id_aula TEXT NOT NULL REFERENCES aule(id) ON DELETE CASCADE,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    PRIMARY KEY (id_aula, id_utente)
);
CREATE TABLE IF NOT EXISTS oggetti_aula (
    id_aula TEXT NOT NULL REFERENCES aule(id) ON DELETE CASCADE,
    giorno TEXT NOT NULL,
    mese TEXT NOT NULL,
    oggetto TEXT NOT NULL,
    PRIMARY KEY (id_aula, giorno),
    UNIQUE (id_aula, mese, oggetto)
);
CREATE TABLE IF NOT EXISTS sessioni (
    id TEXT PRIMARY KEY,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    modalita TEXT NOT NULL,
    id_corso TEXT REFERENCES corsi(id) ON DELETE SET NULL,
    minuti_previsti INTEGER NOT NULL,
    codice_stanza TEXT NOT NULL,
    inizio TEXT NOT NULL,
    ultimo_battito TEXT NOT NULL,
    secondi INTEGER NOT NULL DEFAULT 0,
    monete INTEGER NOT NULL DEFAULT 0,
    monete_extra INTEGER NOT NULL DEFAULT 0,
    in_gruppo INTEGER NOT NULL DEFAULT 0,
    stato TEXT NOT NULL DEFAULT 'aperta',
    nota TEXT NOT NULL DEFAULT '',
    riepilogo TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS giorni (
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    giorno TEXT NOT NULL,
    secondi INTEGER NOT NULL DEFAULT 0,
    stato TEXT NOT NULL DEFAULT 'iniziato',
    PRIMARY KEY (id_utente, giorno)
);
CREATE TABLE IF NOT EXISTS giorni_amici (
    primo TEXT NOT NULL,
    secondo TEXT NOT NULL,
    giorno TEXT NOT NULL,
    PRIMARY KEY (primo, secondo, giorno),
    FOREIGN KEY (primo, secondo) REFERENCES amicizie(primo, secondo) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS giorni_gruppo (
    id_gruppo TEXT NOT NULL REFERENCES gruppi(id) ON DELETE CASCADE,
    giorno TEXT NOT NULL,
    PRIMARY KEY (id_gruppo, giorno)
);
CREATE TABLE IF NOT EXISTS kudos (
    id_sessione TEXT NOT NULL REFERENCES sessioni(id) ON DELETE CASCADE,
    da TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    creato TEXT NOT NULL,
    PRIMARY KEY (id_sessione, da)
);
CREATE TABLE IF NOT EXISTS stanze (
    codice TEXT PRIMARY KEY,
    id_creatore TEXT NOT NULL,
    stato TEXT NOT NULL,
    aggiornata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stanze_fogli (
    codice TEXT NOT NULL REFERENCES stanze(codice) ON DELETE CASCADE,
    foglio INTEGER NOT NULL,
    sfondo TEXT,
    tratti TEXT NOT NULL,
    PRIMARY KEY (codice, foglio)
);
CREATE TABLE IF NOT EXISTS stanze_aule (
    id_aula TEXT PRIMARY KEY REFERENCES aule(id) ON DELETE CASCADE,
    codice TEXT NOT NULL REFERENCES stanze(codice) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS documenti (
    id TEXT PRIMARY KEY,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    id_aula TEXT REFERENCES aule(id) ON DELETE SET NULL,
    id_corso TEXT,
    titolo TEXT NOT NULL,
    pronto INTEGER NOT NULL DEFAULT 0,
    creato TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pagine (
    id_documento TEXT NOT NULL REFERENCES documenti(id) ON DELETE CASCADE,
    numero INTEGER NOT NULL,
    testo TEXT NOT NULL,
    PRIMARY KEY (id_documento, numero)
);
CREATE TABLE IF NOT EXISTS pezzi (
    id_documento TEXT NOT NULL REFERENCES documenti(id) ON DELETE CASCADE,
    posizione INTEGER NOT NULL,
    pagina INTEGER NOT NULL,
    testo TEXT NOT NULL,
    vettore BYTEA,
    PRIMARY KEY (id_documento, posizione)
);
CREATE TABLE IF NOT EXISTS materiali (
    id_documento TEXT NOT NULL REFERENCES documenti(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    contenuto TEXT NOT NULL,
    creato TEXT NOT NULL,
    PRIMARY KEY (id_documento, tipo)
);
CREATE TABLE IF NOT EXISTS risposte (
    id_documento TEXT NOT NULL REFERENCES documenti(id) ON DELETE CASCADE,
    domanda TEXT NOT NULL,
    risposta TEXT NOT NULL,
    PRIMARY KEY (id_documento, domanda)
);
CREATE TABLE IF NOT EXISTS spese_ai (
    id TEXT PRIMARY KEY,
    quando TEXT NOT NULL,
    funzione TEXT NOT NULL,
    modello TEXT NOT NULL,
    token_entrata INTEGER NOT NULL,
    token_uscita INTEGER NOT NULL,
    neuroni REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pausa_ai (
    id INTEGER PRIMARY KEY,
    riprova TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mazzi (
    id TEXT PRIMARY KEY,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    id_aula TEXT REFERENCES aule(id) ON DELETE SET NULL,
    id_corso TEXT,
    id_documento TEXT REFERENCES documenti(id) ON DELETE SET NULL,
    nome TEXT NOT NULL,
    creato TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS carte (
    id TEXT PRIMARY KEY,
    id_mazzo TEXT NOT NULL REFERENCES mazzi(id) ON DELETE CASCADE,
    fronte TEXT NOT NULL,
    retro TEXT NOT NULL,
    pagina INTEGER,
    creata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ripassi (
    id_carta TEXT NOT NULL REFERENCES carte(id) ON DELETE CASCADE,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    scatola INTEGER NOT NULL,
    scade TEXT NOT NULL,
    PRIMARY KEY (id_carta, id_utente)
);
CREATE TABLE IF NOT EXISTS mappe (
    id TEXT PRIMARY KEY,
    id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
    id_aula TEXT REFERENCES aule(id) ON DELETE SET NULL,
    id_corso TEXT,
    nome TEXT NOT NULL,
    contenuto TEXT NOT NULL,
    modificata TEXT NOT NULL
);
