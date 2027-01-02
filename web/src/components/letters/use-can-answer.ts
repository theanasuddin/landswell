import { useInDemo } from "@/components/demo/use-in-demo";
import type { WrittenTexts } from "@/lib/api/client";
import { recordingOf, type Asked } from "@/lib/forms";

/** Whether an answer can be written for them: by a model that has time today, or in the demo when
 * there's a recording of one. */
export function useCanAnswer(texts: WrittenTexts): (asked: Asked) => boolean {
  const inDemo = useInDemo();
  return (asked) =>
    inDemo ? recordingOf(texts, asked) !== undefined : texts.can_write && texts.answers_left > 0;
}
