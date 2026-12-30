CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,chain TEXT NOT NULL,address TEXT NOT NULL,created INTEGER NOT NULL,body TEXT NOT NULL,digest TEXT NOT NULL);
--> statement-breakpoint
            CREATE INDEX IF NOT EXISTS report_lookup ON reports(chain,address,created DESC);
--> statement-breakpoint
            CREATE TABLE IF NOT EXISTS workspaces(id TEXT PRIMARY KEY,token_hash TEXT UNIQUE NOT NULL,created INTEGER NOT NULL);
--> statement-breakpoint
            CREATE TABLE IF NOT EXISTS watches(id TEXT PRIMARY KEY,workspace TEXT NOT NULL REFERENCES workspaces(id),chain TEXT NOT NULL,address TEXT NOT NULL,last_report TEXT REFERENCES reports(id),checked INTEGER NOT NULL DEFAULT 0,error TEXT,UNIQUE(workspace,chain,address));
--> statement-breakpoint
            CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY,workspace TEXT NOT NULL REFERENCES workspaces(id),watch TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,created INTEGER NOT NULL,body TEXT NOT NULL,report TEXT REFERENCES reports(id));
--> statement-breakpoint
            CREATE TABLE IF NOT EXISTS listings(id TEXT PRIMARY KEY,workspace TEXT NOT NULL REFERENCES workspaces(id),created INTEGER NOT NULL,chain TEXT NOT NULL,address TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,website TEXT NOT NULL,proof TEXT NOT NULL,description TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending');
--> statement-breakpoint
CREATE TABLE IF NOT EXISTS quota (bucket TEXT PRIMARY KEY, count INTEGER NOT NULL, expires INTEGER NOT NULL);
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS quota_expiry ON quota(expires);
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS watches_by_workspace ON watches(workspace);
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS listings_by_workspace ON listings(workspace);
--> statement-breakpoint
CREATE INDEX IF NOT EXISTS alerts_by_workspace ON alerts(workspace);
