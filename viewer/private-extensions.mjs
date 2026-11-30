// File types that must never reach the public site: version source archives and
// downloaded source videos. Shared by the build filter and the server's deny check.
export const PRIVATE_EXTENSIONS = new Set(['.zip', '.mp4', '.webm', '.mov']);
