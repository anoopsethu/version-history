# Cards

Every story is at most 15 cards: the cover, up to 12 inside cards, the persona and the summary (about a
minute of video). A card is skipped when its data is missing or below the minimum. Hide any card with
`--hide <id>`.

Inside cards belong to groups, and each group has a fixed number of slots, so a new card makes stories
more varied, never longer. The strongest cards of a group win its slots; slots a thin group can't fill go
to the strongest cards left. Cards in the same family never appear together (`glowup`/`diff`/`changelog`,
`screens`/`hoarder`, `color`/`font`). Winners are shown in the order of the table below.

Two shapes, one deck. The story file plays 16:9 cards (1920×1080) when its window is wider than it is tall, as on a
laptop, and the 9:16 story everywhere else. The build renders both shapes: every card as a 9:16 still and a 16:9 still (`stories/`, `stories-wide/`), the video in both
(`version-history.mp4`, `version-history-wide.mp4`), and the summary as a 16:9 image (`summary-wide.png`) too, which is
what Share uses on a laptop. In the player, Save image saves the card on screen, every card in one ZIP, or the summary,
in the shape on screen; Save video asks portrait or landscape. On a laptop the card grows with the window up to 1200px wide.
On 16:9 the logo sits in a top bar above the card, not on the cards (the 16:9 summary image carries the lockup
itself), and the cover title names the person ("<Name>’s Version History 2026") with a line that doesn't repeat the
name. On 16:9 cards the number sits on the left. The sticker sits in one fixed place on the right,
centred on the card's middle line (trimmed to its outline and sized by how big it looks, √(filled area × outline box), so a wide spring, a slim robot
and a solid block all read about as big;
only its tilt changes). The joke's bubble starts up and to its left and moves toward it until its short, bent tail is a
set gap from the sticker's outline, so it never touches it. `?land=1` or `?land=0` forces a shape.

| Group | Slots | Cards |
| --- | --- | --- |
| Your year in numbers | 3 | `glowup` `changelog` `hours` `busiest` `stretch` `streak` `night` `bigone` `diff` |
| Your design brain | 4 | `obsessions` `spacing` `motion` `color` `font` `fonts` `figma` `figmacomments` `finals` |
| How you work with AI | 3 | `manners` `just` `words` `screens` `hoarder` `taste` `agree` `still` `conductor` `toolmaker` `meetings` |
| What you shipped | 1 | `shipped` `confessions` `deletekey` `tickets` |
| Surprise | 1 | one discovery |

| id | Frame | Shows | Needs | Minimum |
| --- | --- | --- | --- | --- |
| `glowup` | Glow-up | First real month vs busiest month: the multiple beside two bars, nothing else | agent sessions | 3 active months, 2× growth |
| `hours` | Hours | Hours spent working with agents (engaged time, parallel sessions counted once) | agent sessions | 10 hours |
| `manners` | Manners | "please" vs "thank you", with a redline ratio | prompts | 10 pleases |
| `just` | The word | Your most-used habit word, from a fixed list (just, a little / a bit, slightly, very, actually, basically, maybe, really, exactly, properly, literally, honestly, super, again; connectors like "also" are left out). "By far" only when it leads the next by 1.5× | prompts | 30 uses, in about 1 prompt in 20 |
| `screens` | Show, don't tell | Screenshots and images pasted into agents, plus screenshots taken | prompts | 30 images |
| `obsessions` | Obsession | The design topic you talked about most (layout, spacing, motion, type, colour, icons, copy…), then the next two | prompts | 100 prompts, 3% share |
| `spacing` | Spacing police | Prompts about spacing, padding or alignment, and the px value you asked for most | prompts | 15 |
| `motion` | Motion | Prompts about animation, transitions, easing, springs | prompts | 15, 2% share |
| `night` | Night shift | Peak hour as a 24-hour chart, prompts after midnight | prompts | 100 prompts |
| `taste` | Taste | Prompts that pushed back (no, wrong, revert, undo) | prompts | 10 |
| `agree` | Yes machine | Short replies like yes, ok, go ahead | prompts | 50 |
| `conductor` | Conductor | Sub-agents started, most at once | Claude Code / Cowork | 10 sub-agents |
| `toolmaker` | Toolmaker | Skills and agent instruction files you wrote | agent sessions | 2 skills or 4 files |
| `busiest` | Busiest day | The day with the most prompts | prompts | 60 that day |
| `stretch` | Marathon | Longest unbroken stretch of agent work | agent sessions | 90 minutes |
| `streak` | Streak | Most days in a row with an agent | agent sessions | 7 days |
| `words` | Word count | Words typed to agents, compared with a book (or the share said out loud, from Wispr Flow) | prompts | 5,000 words |
| `figma` | Design to code | Times agents pulled designs from Figma | Figma connector calls | 10 |
| `meetings` | Meetings vs making | Meeting hours vs agent hours | `--extras` `meeting_hours` | 20 hours |
| `figmacomments` | Feedback | Comments left in Figma | `--extras` `figma_comments` | 20 |
| `tickets` | Done | Tickets moved to done | `--extras` `tickets_closed` | 20 |
| `shipped` | Shipped | Pull requests your agents opened for you (plus commits), or your commits when there are few | agent sessions, git, `--extras` `pull_requests` | 3 PRs or 20 commits |
| `confessions` | Commit confessions | The word in most of your commit messages | git | 30 commits |
| `color` | Colour & font of the year | Two chips of the same size: a paint chip (the hex code you used most in code you committed) and a type specimen (your most-used font). No joke bubble. "Aa" is drawn only in the real font; when it isn't installed, the chip shows the font's name | git | 5 uses |
| `font` | Font of the year | The same card with only the type specimen, when there's no colour. Only well-known public fonts, never a brand's own | git | 3 uses |
| `deletekey` | Delete key | Lines added vs deleted | git | 2,000 deleted |
| `hoarder` | Screenshot hoarder | Screenshots you took | screenshot folder | 100 |
| `finals` | final_FINAL | Files with "final" in the name | Documents, Desktop, Downloads | 5 |
| `fonts` | Font hoarder | Fonts installed this year | ~/Library/Fonts | 5 |
| `still` | Patience | Prompts with "still broken / still not" | prompts | 15 |
| `bigone` | The big one | Share of prompts that went to one project (never named) | agent sessions | 20% across 3+ projects |
| `changelog` | Changelog | The year as release notes: the month each AI tool, main model, helper agents and the first skill arrived (up to four lines), plus a closing "Patch: fixed N spacing issues" line. Its joke is a plain line under the list, not a bubble | agent sessions | 3 dated lines |
| `diff` | Then → now | First vs latest month side by side, like two versions: main agent, prompts, sub-agents | agent sessions | main agent changed or 2× growth |

## Discoveries

Beyond the curated cards, `scripts/discover.py` runs a library of detectors that look for patterns
nobody built a card for. Each finding gets a surprise score from 0 (ordinary) to about 1.5
(remarkable). The deck takes the top one that scores at least 0.5, skipping any that repeats a
curated card it already picked (`overlaps`). It takes one of the 12 inside slots and looks exactly like the
other cards, with no special label.

Detectors only return numbers, weekdays, months, times and words from fixed lists (short
replies, emoji, file types, model names), so nothing typed or named can reach a card. Hide one
with `--hide found-<id>`.

| id | Finds | Shown from |
| --- | --- | --- |
| `found-emoji` | Your most-used emoji | 10 uses |
| `found-reply` | The short reply you sent most ("continue", "try again"…), from a fixed list | 25 |
| `found-exclaim` | Prompts with "!!" | 15 |
| `found-caps` | Prompts typed in ALL CAPS | 8 |
| `found-questions` | Prompts that were questions | 18% of prompts |
| `found-love` | "Love it" and friends | 5 |
| `found-sorry` | Apologies to an agent | 3 |
| `found-praise` | Compliments (perfect, amazing, great job…) | 20 |
| `found-latest` | Your latest prompt, between 1 and 5 am | any |
| `found-earliest` | Your earliest start, between 4 and 7 am | 2 early prompts |
| `found-weekend` | Share of prompts on weekends (very high or almost none) | 18% / 2% |
| `found-quietday` | The weekday you almost never work | under 8% |
| `found-quietmonth` | A month far quieter than the months around it | 55% drop |
| `found-modelswitch` | When your main model changed, and from what | 2 months each side |
| `found-models` | How many models you used | 6 |
| `found-longchat` | Prompts in your longest conversation | 150 |
| `found-concurrent` | Agent sessions running at the same time | 3 |
| `found-latecommits` | Commits after midnight | 5 |
| `found-commitday` | Most commits in one day | 25 |
| `found-filetype` | The file type agents edited most | 50 files, 30% share |
| `found-shotday` | Most screenshots taken in one day | 25 |
| `found-imageday` | Most screenshots shown to agents in one day | 30 |
| `found-finaldepth` | A file named "final" more than once | 2 |
| `found-pop` | Prompts asking to "make it pop" | 8 |
| `found-lorem` | Prompts mentioning lorem ipsum | 5 |
| `found-friday` | Prompts on Friday evenings, after 5 pm | 40, 3% of prompts |
| `found-newyear` | Prompts on 1 January, and when the first one came | 3 |

To add a detector: write a function in `discover.py` that returns `{"score", "facts"}` (safe facts
only), register it in `DETECTORS` and `FAMILY`, and add its copy in `card()`. Every card it makes
must pass `deck.lint` and the name guard.

## Personas

The persona card is an ID card headed "<Name>’s design persona" (no year, no separate name line), with up to
three badges under "Also known as". Picked by comparing each signal with what a strong, agent-heavy designer
reaches in a year:

| Persona | Signal |
| --- | --- |
| The Conductor | Sub-agents and how many ran at once |
| The Prototyper | Commits |
| The Spacing Police | Share of prompts about spacing and alignment |
| The Art Director | Share of prompts that push back |
| The Night Owl | Share of prompts after midnight, late peak hour |
| The Screenshotter | Images per prompt |
| The Toolmaker | Skills and instruction files written |
| The Explorer | Number of agents and models used |
| The Craftsperson | Little or no agent use: screenshots and files lead |
| The Motion Nerd | Share of prompts about motion and animation |
| The Systems Thinker | Share of prompts about design systems: tokens, variants, component libraries |

**Secret personas.** When one signal goes far past the benchmark, a secret persona replaces the usual one and its ID card
gets a foil finish (the shine follows the pointer in the player) and a "Secret" stamp. We never call it rare or rank it:
the build only knows this one person's numbers.

| Secret persona | Unlocked by |
| --- | --- |
| The Agent Maestro | 8 or more helper agents at once and 500+ in the year |
| The Pixel Whisperer | 1px or 2px is the spacing value asked for most (10+ times), with a strong spacing signal |
| The Undo Artist | Pushback in 10%+ of prompts and 150+ times |
| The 3 am Philosopher | 15%+ of prompts after midnight and 25%+ of prompts are questions |

## Comparisons with other designers

A card may compare the person with designers in general only where published research supports it, and it names its
source on the card (small, at the foot). Never a rank or a percentile: no published data says how many commits, pull
requests or skills a designer usually makes, and the build only knows this one person's numbers. A comparison takes
the joke's place and wins over a special-number joke. Kept in `COMPARE` in `deck.py`.

| Card | Line | Source |
| --- | --- | --- |
| `shipped` | Only 1 in 8 designers write production code. | UX Tools, State of Prototyping Spring 2026 (n = 1,478, self-selected, CC BY 4.0): 193 of 1,478 chose "I write production code" (13.1%; 12.3% of designers), counted from the open raw data on 2026-12-14 |
| `toolmaker` (2+ skills built) | 1 in 4 designers regularly builds their own tools. | Same survey: 374 of 1,478 chose "Yes, I build personal tools regularly" (25.3%) |

The post caption adds the same fact after the dare when that card is the one it brags about. Don't compare with
developers: designers' pull request counts sit far below developer medians (about two a week, per Graphite and
LinearB), so it would read as a put-down.

## Easter eggs

- **Special numbers.** When a card's number is one designers and developers know (404, 1080, 42, 418, 365, powers of two,
  the year itself, palindromes, repeated digits, round thousands), its joke is swapped for one about the number
  (`special_quip` in `deck.py`).
- **End credits and deleted scenes (player only).** After the summary has been up for 12 seconds, the credits roll:
  directed by the person, starring their top agents, then "Deleted scenes", up to three cards that qualified but lost
  their slot. Never in the video or the images, and left off the progress bar so it stays a surprise.
- **In the player.** ⌘Z / ⌘⇧Z (Ctrl Z / Ctrl Y) move back and forward a card. Typing "thank you" adds one to the manners
  card's thank-you count; typing "please" resumes a paused story. On a laptop, clicking a sticker bounces it with a sound
  of its own instead of pausing. Saving the video says how many MB the year came to.
- **Loader.** The logo stacks itself up one version at a time; the story shows only once the stack is whole.

## Copy

All card text lives in `scripts/deck.py`, with slots for numbers. Variants are chosen from a hash of
the person's name, the year and the card, so the same data always gives the same deck.
