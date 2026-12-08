import { RefObject, useEffect } from "react";

let activeCloser: (() => void) | null = null;

export function useMenuDismiss(open: boolean, onClose: () => void, triggerRef: RefObject<HTMLElement | null>, popupRef: RefObject<HTMLElement | null>) {
  useEffect(() => {
    if (!open) return;
    activeCloser?.();
    activeCloser = onClose;
    popupRef.current?.querySelector<HTMLElement>('[role="menuitem"], button, input')?.focus();
    const pointerDown = (event: PointerEvent) => {
      const target = event.target as Node;
      if (!triggerRef.current?.contains(target) && !popupRef.current?.contains(target)) onClose();
    };
    const keyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); onClose(); triggerRef.current?.focus(); return; }
      if (event.key === "Tab") onClose();
      if ((event.key === "ArrowDown" || event.key === "ArrowUp") && popupRef.current?.contains(document.activeElement)) {
        const items = Array.from(popupRef.current.querySelectorAll<HTMLElement>('[role="menuitem"], button, input'));
        const index = items.indexOf(document.activeElement as HTMLElement);
        if (items.length) { event.preventDefault(); items[(index + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus(); }
      }
    };
    document.addEventListener("pointerdown", pointerDown);
    document.addEventListener("keydown", keyDown);
    return () => { document.removeEventListener("pointerdown", pointerDown); document.removeEventListener("keydown", keyDown); if (activeCloser === onClose) activeCloser = null; };
  }, [open, onClose, popupRef, triggerRef]);
}
