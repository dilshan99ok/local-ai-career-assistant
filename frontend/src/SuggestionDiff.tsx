import { Fragment, useMemo } from "react";

// Preserve the original spacing and keep technical names such as C++ and TCP/IP intact.
function tokens(value: string) {
  return value.match(/\s+|[\p{L}\p{N}]+(?:[./’-][\p{L}\p{N}]+)*(?:\+\+|#)?|[^\s]/gu) ?? [];
}

// Older drafts can contain list shuffles and templated punctuation changes.
export function isCosmetic(original: string, proposed: string) {
  const words = (value: string) => tokens(value.toLowerCase())
    .filter(word => /[\p{L}\p{N}]/u.test(word) && !/^(and|including|involving)$/.test(word))
    .sort().join(" ");
  return original.replace(/to simulate real-world/i, "for") === proposed || words(original) === words(proposed);
}

function compare(original: string, proposed: string) {
  const left = tokens(original);
  const right = tokens(proposed);
  const commonLeft = new Set<number>();
  const commonRight = new Set<number>();
  // Bound the longest common subsequence table for unusually large imported paragraphs.
  if ((left.length + 1) * (right.length + 1) > 1_000_000) return { original, proposed };
  const lengths = Array.from({ length: left.length + 1 }, () => new Uint32Array(right.length + 1));
  for (let i = left.length - 1; i >= 0; i--) {
    for (let j = right.length - 1; j >= 0; j--) {
      lengths[i][j] = left[i] === right[j]
        ? lengths[i + 1][j + 1] + (left[i].trim() ? 1 : 0)
        : Math.max(lengths[i + 1][j], lengths[i][j + 1]);
    }
  }
  let i = 0, j = 0;
  while (i < left.length && j < right.length) {
    if (left[i] === right[j]) {
      commonLeft.add(i++);
      commonRight.add(j++);
    } else if (lengths[i + 1][j] >= lengths[i][j + 1]) i++;
    else j++;
  }
  function render(parts: string[], common: Set<number>, Change: "del" | "ins") {
    return parts.map((part, index) => common.has(index) || !part.trim()
      ? <Fragment key={index}>{part}</Fragment>
      : <Change key={index}>{part}</Change>);
  }
  return { original: render(left, commonLeft, "del"), proposed: render(right, commonRight, "ins") };
}

export function SuggestionDiff({ original, proposed, editor }: {
  original: string; proposed: string; editor?: React.ReactNode;
}) {
  const diff = useMemo(() => compare(original, proposed), [original, proposed]);
  return <div className="comparison" aria-label="Original and proposed wording">
    <div><span>Original</span><p>{editor ? original : diff.original}</p></div>
    <div className="comparison__proposed"><span>Proposed</span>{editor || <p>{diff.proposed}</p>}</div>
  </div>;
}
