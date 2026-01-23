import $ from "jquery";

import render_recap_table_body from "../templates/recap_table_body.hbs";
import render_recap_list from "../templates/recap_list.hbs";

import * as browser_history from "./browser_history.ts";
import * as overlays from "./overlays.ts";
import * as recap from "./recap.ts";

function render_widgets(recap_data: recap.RecapData): void {
    const $recap_table = $("#recap_table");
    
    // Debug: Log the data structure
    console.log("Recap data sections:", recap_data.sections);
    if (recap_data.sections && recap_data.sections.length > 0) {
        console.log("First section bullets:", recap_data?.sections[0]?.bullets);
        if (recap_data?.sections[0]?.bullets && recap_data?.sections[0]?.bullets.length > 0) {
            console.log("First bullet:", recap_data?.sections[0]?.bullets[0]);
        }
    }
    
    if ($(".recap-list").length === 0) {
        const rendered = render_recap_table_body({
            context: {
                loading: false,
                error: recap_data.error ? recap_data.msg : null,
                total_unread: recap_data.total_unread,
                sections: recap_data.sections,
            },
        });
        $recap_table.append($(rendered));
    } else {
        const rendered = render_recap_list({
            loading: false,
            error: recap_data.error ? recap_data.msg : null,
            total_unread: recap_data.total_unread,
            sections: recap_data.sections,
        });
        $(".recap-list").replaceWith($(rendered));
    }
}

export function launch(): void {
    $("#recap_table").empty();

    // Show loading state
    const loading_rendered = render_recap_table_body({
        context: {
            loading: true,
            error: null,
            total_unread: 0,
            sections: [],
        },
    });
    $("#recap_table").append($(loading_rendered));

    // We need to force a style calculation on the newly created
    // element in order for the CSS transition to take effect.
    $("#recap_overlay").css("opacity");

    open_overlay();

    // Fetch recap data asynchronously
    recap.fetch_recap().then((recap_data) => {
        render_widgets(recap_data);
    });
}

export function open_overlay(): void {
    overlays.open_overlay({
        name: "recap",
        $overlay: $("#recap_overlay"),
        on_close() {
            browser_history.exit_overlay();
        },
    });
}
