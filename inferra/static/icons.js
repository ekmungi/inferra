// The small icons of the page, each a drawing in the colour of the text around it. An element with data-icon gets the
// drawing of that name when the page starts, and icon(name) gives one for an element made later.

const icons = (() => {
  // {id} stands for the name of a drawing's mask, which must exist once on a page
  const DRAWINGS = {
    model: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><mask id=\"{id}\" maskUnits=\"userSpaceOnUse\" x=\"-4\" y=\"-4\" width=\"32\" height=\"32\"><path d=\"M-4-4h32v32H-4z\" fill=\"#fff\"/><g fill=\"#000\"><path fill=\"none\" stroke=\"#000\" d=\"M3.500 7L12 11.700 20.500 7M12 11.700V22\" stroke-width=\"1.700\"/><path fill=\"none\" stroke=\"#000\" d=\"M7.500 4l9 5v4.500\" stroke-width=\"1.700\"/></g></mask><g mask=\"url(#{id})\"><path d=\"M12 1.500l9 5v11l-9 5-9-5v-11z\" stroke=\"currentColor\" stroke-linejoin=\"round\"/></g></svg>",
    validation: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><mask id=\"{id}\" maskUnits=\"userSpaceOnUse\" x=\"-4\" y=\"-4\" width=\"32\" height=\"32\"><path d=\"M-4-4h32v32H-4z\" fill=\"#fff\"/><g fill=\"#000\"><circle cx=\"17\" cy=\"17.500\" r=\"8\"/><path fill=\"none\" stroke=\"#000\" d=\"M1 14.500l5.500-5.500 5 5\" stroke-width=\"1.800\"/></g></mask><g mask=\"url(#{id})\"><rect x=\"1.500\" y=\"2\" width=\"18\" height=\"16\" rx=\"3.500\"/></g><path fill-rule=\"evenodd\" d=\"M17 11a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM12.600 17.800l1.700-1.700 1.900 1.900 3.700-4.200 1.800 1.600-5.400 6.100z\"/></svg>",
    target: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><mask id=\"{id}\" maskUnits=\"userSpaceOnUse\" x=\"-4\" y=\"-4\" width=\"32\" height=\"32\"><path d=\"M-4-4h32v32H-4z\" fill=\"#fff\"/><g fill=\"#000\"><circle fill=\"none\" stroke=\"#000\" cx=\"10.500\" cy=\"13.500\" r=\"5.500\" stroke-width=\"2\"/><path fill=\"none\" stroke=\"#000\" d=\"M10.500 13.500L21 3\" stroke-width=\"5\"/></g></mask><g mask=\"url(#{id})\"><circle cx=\"10.500\" cy=\"13.500\" r=\"9.500\"/></g><circle cx=\"10.500\" cy=\"13.500\" r=\"2\"/><path fill=\"none\" stroke=\"currentColor\" d=\"M10.500 13.500L20 4M17 3v4h4\"/></svg>",
    comparison: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path fill=\"none\" stroke=\"currentColor\" d=\"M12 3.500V21M7.500 21h9M4.500 8l15-3.500\"/><path d=\"M0 14L4.500 8 9 14a4.500 4.500 0 0 1-9 0zM15 10.500l4.500-6 4.500 6a4.500 4.500 0 0 1-9 0z\"/></svg>",
    search: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path fill=\"none\" stroke=\"currentColor\" d=\"M10.500 3.500a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM15.700 15.700L20.500 20.500\" stroke-width=\"2.400\"/></svg>",
    close: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path fill=\"none\" stroke=\"currentColor\" d=\"M6.500 6.500l11 11M17.500 6.500l-11 11\"/></svg>",
    right: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path fill=\"none\" stroke=\"currentColor\" d=\"M9.500 6l6 6-6 6\"/></svg>",
    run: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M8 5.5v13l10.5-6.5z\"/></svg>",
    stop: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M7.5 7.5h9v9h-9z\"/></svg>",
    columns: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"none\" stroke=\"currentColor\" viewBox=\"0 0 16 16\" stroke-width=\"1.5\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M2 3h12v10H2zM6 3v10M10 3v10\"/></svg>",
    rows: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"none\" stroke=\"currentColor\" viewBox=\"0 0 16 16\" stroke-width=\"1.5\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M2 3h12v10H2zM8 3v10M2 8h12\"/></svg>",
    region: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"none\" stroke=\"currentColor\" viewBox=\"0 0 16 16\" stroke-width=\"1.5\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M2.5 5v-2.5H5M11 2.5h2.5V5M13.5 11v2.5H11M5 13.5H2.5V11M7 2.5h2M7 13.5h2M2.5 7v2M13.5 7v2\"/></svg>",
    plus: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path fill=\"none\" stroke=\"currentColor\" d=\"M12 5v14M5 12h14\"/></svg>",
    cards: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"none\" stroke=\"currentColor\" viewBox=\"0 0 16 16\" stroke-width=\"1.5\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M2.5 2.5h4.5v4.5H2.5z\"/><path d=\"M9 2.5h4.5v4.5H9z\"/><path d=\"M2.5 9h4.5v4.5H2.5z\"/><path d=\"M9 9h4.5v4.5H9z\"/></svg>",
    list: "<svg xmlns=\"http://www.w3.org/2000/svg\" fill=\"currentColor\" viewBox=\"0 0 24 24\" stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path fill=\"none\" stroke=\"currentColor\" d=\"M5 5v14\" stroke-width=\"1.8\"/><circle cx=\"5\" cy=\"5\" r=\"3.6\"/><circle cx=\"5\" cy=\"12.5\" r=\"2.4\"/><circle cx=\"5\" cy=\"19.5\" r=\"2.4\"/><rect x=\"11.5\" y=\"3.2\" width=\"11\" height=\"3.6\" rx=\"1.8\"/><rect x=\"11.5\" y=\"10.7\" width=\"11\" height=\"3.6\" rx=\"1.8\"/><rect x=\"11.5\" y=\"17.7\" width=\"6.5\" height=\"3.6\" rx=\"1.8\"/></svg>",
  };
  let made = 0;

  /** The markup of a drawing with a mask name of its own; an unknown name gives "". */
  function markup(name) {
    made += 1;
    return (DRAWINGS[name] || "").replaceAll("{id}", `icon-${made}`);
  }

  /** Put the drawing named by data-icon into every element under root that waits for one. */
  function fill(root) {
    root.querySelectorAll("[data-icon]").forEach((element) => {
      element.innerHTML = markup(element.dataset.icon); // only the fixed drawings above, never text from outside
      element.setAttribute("aria-hidden", "true");
    });
  }

  return { markup, fill, names: Object.keys(DRAWINGS) };
})();

if (typeof document !== "undefined") icons.fill(document);
if (typeof module !== "undefined") module.exports = icons; // for the tests, which run in Node
