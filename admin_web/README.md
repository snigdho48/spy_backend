# Spy Love admin panel

Staff web console for users, workspaces, packages, and feature prices.

## Run

1. Start the Django API on `http://localhost:8000`.
2. Create a staff user if needed:

```bash
python backend/manage.py createsuperuser
```

3. In this folder:

```bash
copy .env.example .env.local
npm install
npm run dev
```

Open [http://localhost:3001](http://localhost:3001). Only `is_staff` accounts can enter.
