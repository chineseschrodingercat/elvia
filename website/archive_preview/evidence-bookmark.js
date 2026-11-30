// Older shared links sometimes pointed directly to an argument on the original case.
if (/^#(?:problem-\d+(?:-[\w-]+)?|supporting-evidence|key-findings-title)$/.test(location.hash)) {
  const original = new URL(location.href);
  original.searchParams.set("version", "v1");
  location.replace(original);
}
