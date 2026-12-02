package com.agile.studentapp;

import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.control.ComboBox;
import javafx.scene.control.Spinner;
import javafx.scene.layout.GridPane;
import javafx.scene.text.Text;
import org.json.simple.JSONObject;
import org.json.simple.JSONValue;

import java.io.*;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.util.Date;
import java.util.Objects;

public class ExtraFunctions {

    public static void initGrid(GridPane grid) {
        grid.setAlignment(Pos.CENTER);
        grid.setHgap(10);
        grid.setVgap(10);
        grid.setPadding(new Insets(25, 25, 25, 25));
    }

    public static void setAnswers(BufferedWriter bw, String description, String answer) throws IOException {
        bw.write(description + ": " + answer);
        bw.newLine();
    }

    public static JSONObject jsonifyResults (Spinner q3box, Spinner q4box, Spinner q5box, Spinner q6box, Spinner q7box, ComboBox q8box, ComboBox q9box, ComboBox q10box, ComboBox q11box) {

        String goal = (Objects.equals(q10box.getValue().toString(), "Remember Materials")) ? "remember_material" : "finish_coursework";

        String outcome = switch (q11box.getValue().toString()) {
            case "Helped" -> "helped";
            case "Didn't Help" -> "did_not_help";
            default -> "not_tried";
        };

        JSONObject parent = new JSONObject();
        JSONObject last_check_in =  new JSONObject();
        last_check_in.put("goal", goal);
        last_check_in.put("outcome", outcome);
        parent.put("previous_exam_score", q3box.getValue());
        parent.put("attendance_percentage", q4box.getValue());
        parent.put("study_hours_per_day", q5box.getValue());
        parent.put("practice_tests_completed", q6box.getValue());
        parent.put("exam_preparation_days", q7box.getValue());
        parent.put("revision_frequency", q8box.getValue().toString());
        parent.put("study_method", q9box.getValue().toString());
        parent.put("goal", goal);
        parent.put("last_check_in", last_check_in);

        String jsonable = "{\"previous_exam_score\": " + q3box.getValue().toString() + ", " +
                "\"attendance_percentage\": " + q4box.getValue().toString() + ", " +
                "\"study_hours_per_day\": " + q5box.getValue().toString() + ", " +
                "\"practice_tests_completed\": " + q6box.getValue().toString() + ", " +
                "\"exam_preparation_days\": " + q7box.getValue().toString() + ", " +
                "\"revision_frequency\": " + "\"" + q8box.getValue().toString() + "\"" + ", " +
                "\"study_method\": " + "\"" + q9box.getValue().toString() + "\"" + ", " +
                "\"goal\": " + "\"" + goal + "\"" + ", " +
                "\"last_check_in\": { " +
                "\"goal\": " + "\"" + goal + "\"" + ", " +
                "\"outcome\": " + "\"" + outcome + "\"" +
                "}}";
        return parent;
    }

    public static JSONObject getAI (JSONObject input) {
        String formatted_input = input.toJSONString();
        try {
            URL url = new URI("http://localhost:8000/v1/study-check-ins").toURL();
            HttpURLConnection con = (HttpURLConnection) url.openConnection();

            con.setRequestMethod("POST");
            con.setDoOutput(true);
            con.setRequestProperty("Content-Type", "application/json");

            try (DataOutputStream os = new DataOutputStream(con.getOutputStream())) {
                os.writeBytes(formatted_input);
                os.flush();
            }

            StringBuilder response = new StringBuilder();
            try (BufferedReader reader = new BufferedReader( new InputStreamReader( con.getInputStream()))) {
                    String line;
                    while ((line = reader.readLine()) != null) {
                    response.append(line);
                }
            }
            con.disconnect();

            return (JSONObject)JSONValue.parse(response.toString());

        } catch (IOException e) {
            System.out.println("Connection error!");
            e.printStackTrace();
            return null;
        } catch (URISyntaxException e) {
            System.out.println("This shouldn't happen!");
            e.printStackTrace();
            return null;
        }
    }

    public static void writeToFile(Spinner q1box, ComboBox q2box, Spinner q3box,
                             Spinner q4box, Spinner q5box, Spinner q6box, Spinner q7box,
                             ComboBox q8box, ComboBox q9box, ComboBox q10box,
                             ComboBox q12box, Text exam_predict, Text ai_action, Text ai_reason, Text ai_followup) {
        PrintWriter fw = null;
        Date d = new Date();
        String dateString = d.toString().replaceAll(" ", "_");
        dateString = dateString.replaceAll(":", "_");
        try {
            fw = new PrintWriter(dateString+".txt");
            BufferedWriter bw = new BufferedWriter(fw);
            setAnswers(bw, "Age", q1box.getValue().toString());
            setAnswers(bw, "Gender", q2box.getValue().toString());
            setAnswers(bw, "Last Exam Score", q3box.getValue().toString());
            setAnswers(bw, "Attendance Percentage", q4box.getValue().toString());
            setAnswers(bw, "Hours Studied/Day", q5box.getValue().toString());
            setAnswers(bw, "Practice Tests Completed", q6box.getValue().toString());
            setAnswers(bw, "Exam Preparation Days", q7box.getValue().toString());
            setAnswers(bw, "Revision Frequency", q8box.getValue().toString());
            setAnswers(bw, "Study Method", q9box.getValue().toString());
            setAnswers(bw, "Goal", q10box.getValue().toString());
            setAnswers(bw, "Last Outcome", q12box.getValue().toString());
            bw.write("Predicted exam results: " + exam_predict.getText());
            bw.newLine();
            bw.write("Recommended Action: " + ai_action.getText());
            bw.newLine();
            bw.write("Reason for recommendation: " + ai_reason.getText());
            bw.newLine();
            bw.write("Follow-up: " + ai_followup.getText());
            bw.newLine();
            bw.close();
            fw.close();
        } catch (IOException e) {
            e.printStackTrace();
            if (fw != null) fw.close();
        }
    }
}
