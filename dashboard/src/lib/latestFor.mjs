// Which answer a page may show. A page that loads for the class that is open can get two answers in either order: the
// class before it answers late, or a save's reload crosses a class change. Only the newest load for the class that is
// open now is shown.
export function latestFor() {
  let openId = null;
  let newest = 0;
  return {
    /** The class that is open now. */
    open(id) { openId = id; },
    /** Starts a load for a class; the function it returns says whether that load is still the one to show. */
    start(id) {
      if (id !== openId) return () => false;
      newest += 1;
      const mine = newest;
      return () => id === openId && mine === newest;
    },
  };
}
