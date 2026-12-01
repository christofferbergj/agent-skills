# Links

The sections are cross-linked rigorously, and every link is checked.

## Cross-link rules

- **Learn and Guides to Reference**: every inline-code mention of a public export links to its entry. Every mention, not only the first.
- **Guides to Learn**: every concept a Guide relies on links to its home in Learn.
- **Reference to Learn**: every entry links to at least one Learn heading.

The cross-links check fails the build on an unlinked export mention in Learn or a Guide, and on an entry with no link to Learn.

## The link check

Check internal links against the built site. Follow page redirects, then resolve the fragment on the destination page. A current heading or a retained alias can supply the target. A broken link or anchor fails the build.

## The URL list and redirects

The repo commits a manifest of every published page URL and heading fragment. The build regenerates it from the previous published manifest and the current site's URLs. Mark retired URLs so moves and removals show up in the review diff and later releases still test their redirects and aliases.

Run the redirects check against the built site for every historical URL and fragment:

- A page that moves needs a redirect to its new home.
- For a renamed heading on the same page, keep its old fragment ID as an alias. When the heading moves to another page and the old page stays published, keep an anchor at the original location linking to the new heading, or forward the fragment in the browser. Check the original page URL with its fragment. A server cannot redirect a fragment.
- For a removal with no direct replacement (a deleted export), redirect a removed page to its nearest surviving parent. For a removed anchor, keep its fragment ID as an alias at the nearest surviving section on the original page or its redirect destination.

Redirects and aliases stay for good. A link in an old tweet or answer keeps working.
