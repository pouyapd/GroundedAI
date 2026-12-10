import type { Api } from "../api/client";

/** Opens the stored original in a new tab, a PDF at the given page. Throws when it cannot. */
export async function openDocument(api: Api, documentId: string, page: number | null): Promise<void> {
  if (!api.documentFile) throw new Error("This deployment does not keep the original files.");
  const blob = await api.documentFile(documentId);
  const url = URL.createObjectURL(blob);
  const fragment = blob.type === "application/pdf" && page !== null ? `#page=${page}` : "";
  window.open(url + fragment, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function download(name: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
