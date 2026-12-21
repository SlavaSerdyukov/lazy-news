-- SQLite dump generated with M2a editorial.py at 4d4888d.
BEGIN TRANSACTION;
CREATE TABLE article(id INTEGER PRIMARY KEY, event TEXT NOT NULL REFERENCES event,
                     published TEXT NOT NULL, captured TEXT NOT NULL, digest TEXT NOT NULL,
                     fact TEXT NOT NULL, UNIQUE(event,captured)) STRICT;
INSERT INTO "article" VALUES(1,'liro','2032-05-17T16:30:00Z','2032-05-17T17:00:00Z','ddd2b90e4076261fc3744dc81478ae8ee3fe0f7fa461bec3077c6b01aa72c2ac','Вымысел. На острове Лиро открыли ветку трамвая с 12 остановками.');
INSERT INTO "article" VALUES(2,'tavi','2032-05-17T11:20:00Z','2032-05-17T17:00:00Z','7ae9e88c514f3bcd61d3853ef7c0d605ac53c9989f44b66527245442d9c69ec7','Вымысел. Обсерватория Тави опубликовала 24 снимка туманности Неро.');
CREATE TABLE edition(day TEXT PRIMARY KEY) STRICT;
INSERT INTO "edition" VALUES('2032-05-17');
CREATE TABLE event(id TEXT PRIMARY KEY, source TEXT NOT NULL REFERENCES source,
                   url TEXT NOT NULL UNIQUE) STRICT;
INSERT INTO "event" VALUES('liro','fixture','https://demo.invalid/rail');
INSERT INTO "event" VALUES('tavi','fixture','https://demo.invalid/sky');
CREATE TABLE history(id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revision,
                     state TEXT NOT NULL CHECK(state IN ('draft','approved','withdrawn')),
                     changed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                     UNIQUE(revision,state)) STRICT;
INSERT INTO "history" VALUES(1,1,'draft','2026-12-17 20:11:52');
INSERT INTO "history" VALUES(2,2,'draft','2026-12-17 20:11:52');
INSERT INTO "history" VALUES(3,1,'approved','2026-12-17 20:11:52');
INSERT INTO "history" VALUES(4,2,'approved','2026-12-17 20:11:52');
INSERT INTO "history" VALUES(5,3,'draft','2026-12-17 20:11:52');
INSERT INTO "history" VALUES(6,3,'approved','2026-12-17 20:11:52');
INSERT INTO "history" VALUES(7,3,'withdrawn','2026-12-17 20:11:52');
CREATE TABLE revision(id INTEGER PRIMARY KEY, article INTEGER NOT NULL REFERENCES article,
                      day TEXT NOT NULL REFERENCES edition, ru TEXT NOT NULL, en TEXT NOT NULL,
                      UNIQUE(article,en), CHECK(length(ru)>0 AND length(en)>0)) STRICT;
INSERT INTO "revision" VALUES(1,1,'2032-05-17','Вымысел. На острове Лиро открыли ветку трамвая с 12 остановками.','A tram line with 12 stops opened on Liro Island.');
INSERT INTO "revision" VALUES(2,2,'2032-05-17','Вымысел. Обсерватория Тави опубликовала 24 снимка туманности Неро.','Tavi Observatory released 24 images of the Nero Nebula.');
INSERT INTO "revision" VALUES(3,1,'2032-05-17','Вымысел. На острове Лиро открыли ветку трамвая с 12 остановками.','A 12-stop tram line opened on Liro Island.');
CREATE TABLE source(id TEXT PRIMARY KEY CHECK(id='fixture'), credit TEXT NOT NULL,
                    license TEXT NOT NULL CHECK(license='synthetic-only')) STRICT;
INSERT INTO "source" VALUES('fixture','Lazy News Demo','synthetic-only');
COMMIT;
PRAGMA user_version=1;
