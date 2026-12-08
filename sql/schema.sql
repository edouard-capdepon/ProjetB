-- Socle de la base smallcaps.
-- Principe directeur : aucune valeur sans sa source ni sa date d'arrêté.
-- NULL est une information, pas une erreur à combler.

CREATE TABLE IF NOT EXISTS societe (
    isin          text PRIMARY KEY,
    nom           text NOT NULL,
    mnemonique    text,                   -- code Euronext, ex. « AM » -> AM.PA
    pays          text,
    premier_vu    timestamptz NOT NULL,
    dernier_vu    timestamptz NOT NULL
);

-- Un dépôt d'information réglementée transmis par l'AMF.
CREATE TABLE IF NOT EXISTS depot (
    uin           text PRIMARY KEY,       -- uin_idt_uin, identifiant du dépôt
    isin          text REFERENCES societe(isin),
    nom_depose    text,                   -- nom tel qu'il figure dans le dépôt
    date_amf      timestamptz NOT NULL,
    type_info     text,
    sous_type     text,
    langue        text,
    diffuseur     text,
    url_document  text,
    source        text NOT NULL DEFAULT 'info-financiere',
    collecte_le   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS depot_date_idx      ON depot (date_amf DESC);
CREATE INDEX IF NOT EXISTS depot_isin_date_idx ON depot (isin, date_amf DESC);
CREATE INDEX IF NOT EXISTS depot_soustype_idx  ON depot (sous_type);

-- Cours de clôture. Alimentée séparément.
CREATE TABLE IF NOT EXISTS cours (
    isin          text NOT NULL REFERENCES societe(isin),
    seance        date NOT NULL,
    ouverture     numeric,
    haut          numeric,
    bas           numeric,
    cloture       numeric,
    volume        bigint,
    source        text NOT NULL,
    collecte_le   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (isin, seance)
);

-- Nombre d'actions et de droits de vote, extrait des déclarations mensuelles.
-- Vide en V1 : les chiffres sont dans le PDF, pas dans les métadonnées de l'API.
CREATE TABLE IF NOT EXISTS capital (
    isin            text NOT NULL REFERENCES societe(isin),
    date_arrete     date NOT NULL,
    nb_actions      bigint,
    nb_droits_vote  bigint,
    uin_source      text REFERENCES depot(uin),
    source          text NOT NULL,
    collecte_le     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (isin, date_arrete)
);

-- Journal des exécutions : sans lui on ne sait pas si un trou vient
-- d'une absence d'actualité ou d'une collecte qui a échoué en silence.
CREATE TABLE IF NOT EXISTS collecte (
    id            bigserial PRIMARY KEY,
    source        text NOT NULL,
    debut         timestamptz NOT NULL,
    fin           timestamptz,
    lus           integer DEFAULT 0,
    inseres       integer DEFAULT 0,
    erreur        text
);
