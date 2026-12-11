// Preserve the latest three runs/releases. Delete only completed runs older
// than ten days, and remove the tags belonging to deleted releases.
module.exports = async ({ github, context, core, now = Date.now() }) => {
  const { owner, repo } = context.repo;
  const newestFirst = (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id - a.id;
  const runs = await github.paginate(github.rest.actions.listWorkflowRuns, {
    owner, repo, workflow_id: 'Build_OP_Phicomm_K1K2.yml', per_page: 100,
  });
  const cutoff = now - 10 * 24 * 60 * 60 * 1000;
  for (const run of runs.sort(newestFirst).slice(3)) {
    if (run.id === context.runId || run.status !== 'completed' || !(Date.parse(run.created_at) < cutoff)) continue;
    await github.rest.actions.deleteWorkflowRun({ owner, repo, run_id: run.id });
    core.info(`Deleted workflow run ${run.id}`);
  }

  const releases = await github.paginate(github.rest.repos.listReleases, { owner, repo, per_page: 100 });
  const published = releases.filter(release => !release.draft).sort(newestFirst);
  const protectedTags = new Set([
    ...published.slice(0, 3), ...releases.filter(release => release.draft),
  ].map(release => release.tag_name));
  for (const release of published.slice(3)) {
    await github.rest.repos.deleteRelease({ owner, repo, release_id: release.id });
    if (!release.tag_name || protectedTags.has(release.tag_name)) continue;
    try {
      await github.rest.git.deleteRef({ owner, repo, ref: `tags/${release.tag_name}` });
    } catch (error) {
      if (error.status !== 404) throw error;
    }
    core.info(`Deleted release ${release.id} and tag ${release.tag_name}`);
  }
};
