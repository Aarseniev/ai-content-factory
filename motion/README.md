# Video design (Remotion)

The studio makes each video with this project. It passes the content as props: the lines of the script, the voice, the time of every word, the pictures, the brand colours and the style (`kinetic`, `captions` or `broll`). See `src/types.ts`.

```bash
npm ci
npm run dev        # Remotion Studio with a small sample
npm run lint       # ESLint and TypeScript
npx remotion render src/index.ts Short out.mp4 --props=props.json
```

Music, sounds and font: [public/CREDITS.md](public/CREDITS.md). Remotion is free for individuals and companies with up to 3 people, larger companies need a [company licence](https://www.remotion.dev/license).
