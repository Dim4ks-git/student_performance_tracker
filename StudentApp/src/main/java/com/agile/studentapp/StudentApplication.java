package com.agile.studentapp;

import javafx.application.Application;
import javafx.beans.Observable;
import javafx.beans.binding.Bindings;
import javafx.beans.binding.BooleanBinding;
import javafx.beans.value.ObservableObjectValue;
import javafx.collections.FXCollections;
import javafx.collections.ObservableList;
import javafx.event.ActionEvent;
import javafx.event.EventHandler;
import javafx.scene.control.*;
import javafx.scene.Scene;
import javafx.scene.layout.GridPane;
import javafx.scene.text.Font;
import javafx.scene.text.FontWeight;
import javafx.scene.text.Text;
import javafx.stage.Stage;
import org.json.simple.JSONObject;

import java.io.IOException;
import java.text.DecimalFormat;

import static com.agile.studentapp.ExtraFunctions.*;

public class StudentApplication extends Application {
    @Override
    public void start(Stage primaryStage) throws IOException {
        primaryStage.setTitle("Student Form");

        // Creating GridPane
        GridPane grid = new GridPane();
        initGrid(grid);

        // Creating/Setting Scene
        Scene formScene = new Scene(grid, 960, 720);
        primaryStage.setScene(formScene);


        Text sceneTitle = new Text("Student Form");
        sceneTitle.setFont(Font.font("Tahoma", FontWeight.NORMAL, 20));
        grid.add(sceneTitle, 0, 0, 2, 1);

        Label q1 = new Label("How old are you?");
        grid.add(q1, 0, 1);

        Spinner q1box = new Spinner(14, 21, 16);
        q1box.setEditable(true);
        grid.add(q1box, 1, 1);

        Label q2 = new Label("What gender do you identify as?");
        grid.add(q2, 0, 2);

        ObservableList<String> q2options =
                FXCollections.observableArrayList(
                        "Male",
                        "Female",
                        "Other"
                );
        final ComboBox q2box = new ComboBox(q2options);
        grid.add(q2box, 1, 2);

        Label q3 = new Label("What score did you receive on your previous exam?");
        grid.add(q3, 0, 3);

        Spinner q3box = new Spinner(0, 100, 50);
        q3box.setEditable(true);
        grid.add(q3box, 1, 3);

        Label q4 = new Label("What is your attendance percentage?");
        grid.add(q4, 0, 4);

        Spinner q4box = new Spinner(0, 100, 50);
        q4box.setEditable(true);
        grid.add(q4box, 1, 4);

        Label q5 = new Label("How many hours a day do you study?");
        grid.add(q5, 0, 5);

        Spinner q5box = new Spinner(0, 24, 0);
        q5box.setEditable(true);
        grid.add(q5box, 1, 5);

        Label q6 = new Label("How many practice tests have you completed?");
        grid.add(q6, 0, 6);

        Spinner q6box = new Spinner(0, 50, 0);
        q6box.setEditable(true);
        grid.add(q6box, 1, 6);

        Label q7 = new Label("How many days do you take to prepare for an exam?");
        grid.add(q7, 0, 7);

        Spinner q7box = new Spinner(0, 50, 0);
        q7box.setEditable(true);
        grid.add(q7box, 1, 7);


        Label q8 = new Label("How often do you revise for exams?");
        grid.add(q8, 0, 8);

        ObservableList<String> q8options =
                FXCollections.observableArrayList(
                        "Daily",
                        "Weekly",
                        "Rarely"
                );
        final ComboBox q8box = new ComboBox(q8options);
        grid.add(q8box, 1, 8);

        Label q9 = new Label("What is your main method for studying?");
        grid.add(q9, 0, 9);

        ObservableList<String> q9options =
                FXCollections.observableArrayList(
                        "Flashcards",
                        "Group Study",
                        "Practice Tests",
                        "Self-Reading",
                        "Summarizing"
                );
        final ComboBox q9box = new ComboBox(q9options);
        grid.add(q9box, 1, 9);

        Label q10 = new Label("What is your main goal?");
        grid.add(q10, 0, 10);

        ObservableList<String> q10options =
                FXCollections.observableArrayList(
                        "Remember Materials",
                        "Finish Coursework"
                );
        final ComboBox q10box = new ComboBox(q10options);
        grid.add(q10box, 1, 10);

        Label q11 = new Label("What happened the last time you used your technique?");
        grid.add(q11, 0, 11);

        ObservableList<String> q11options =
                FXCollections.observableArrayList(
                        "Helped",
                        "Didn't Help",
                        "(Didn't Try)"
                );
        final ComboBox q11box = new ComboBox(q11options);
        grid.add(q11box, 1, 11);


        // SCREEN TWO

        GridPane grid2 = new GridPane();
        initGrid(grid2);

        Scene resultScene = new Scene(grid2, 960, 720);

        Text scene2Title = new Text("Results");
        scene2Title.setFont(Font.font("Tahoma", FontWeight.BOLD, 20));
        grid2.add(scene2Title, 0, 0, 2, 1);

        Text subtitle = new Text("Predicted exam results:");
        subtitle.setFont(Font.font("Tahoma", FontWeight.NORMAL, 18));
        grid2.add(subtitle, 0, 2, 2, 1);

        Text examPredictText = new Text("ERROR GETTING AI RESPONSE");
        examPredictText.setFont(Font.font("Tahoma", FontWeight.BOLD, 20));
        grid2.add(examPredictText, 0, 3, 2, 1);

        Text aiActionText = new Text("ERROR GETTING AI RESPONSE");
        aiActionText.setFont(Font.font("Tahoma", FontWeight.NORMAL, 16));
        grid2.add(aiActionText, 0, 5, 2, 1);

        Text aiReasonText = new Text("ERROR GETTING AI RESPONSE");
        aiReasonText.setFont(Font.font("Tahoma", FontWeight.NORMAL, 16));
        grid2.add(aiReasonText, 0, 6, 2, 1);

        Text aiFollowupText = new Text("ERROR GETTING AI RESPONSE");
        aiFollowupText.setFont(Font.font("Tahoma", FontWeight.NORMAL, 16));
        grid2.add(aiFollowupText, 0, 7, 2, 1);

        Button saveButton = new Button("Save to File");
        saveButton.setFont(Font.font("Tahoma", FontWeight.NORMAL, 14));
        saveButton.setOnAction(_ -> {
            writeToFile(q1box, q2box, q3box, q4box, q5box, q6box, q7box, q8box, q9box, q10box, q11box, examPredictText, aiActionText, aiReasonText, aiFollowupText);
            primaryStage.close();
        });

        Button exitButton = new Button("Exit Without Saving");
        exitButton.setFont(Font.font("Tahoma", FontWeight.NORMAL, 14));
        exitButton.setOnAction(_ -> primaryStage.close());

        grid2.add(saveButton, 0, 15);
        grid2.add(exitButton, 1, 15);

        Button submitButton = new Button("Submit");
        submitButton.setFont(Font.font("Tahoma", FontWeight.NORMAL, 14));
        submitButton.setOnAction(e -> {
            JSONObject jsoned = jsonifyResults(q3box, q4box, q5box, q6box, q7box, q8box, q9box, q10box, q11box);
            JSONObject response = getAI(jsoned);


            if (response != null) {

                // Setting predicted exam score
                double exam_res = Double.parseDouble(response.get("estimated_exam_score").toString());
                DecimalFormat df = new DecimalFormat("#.##");
                examPredictText.setText(df.format(exam_res));

                // Setting other AI text
                JSONObject recommendation = (JSONObject)(response.get("recommendation"));
                aiActionText.setText("Recommended Action: " + recommendation.get("action").toString());
                aiReasonText.setText("Reason: " + recommendation.get("reason").toString());
                aiFollowupText.setText("Follow-up: " + recommendation.get("follow_up").toString());
            }

            primaryStage.setScene(resultScene);
        });


        // Making the button inactive unless all combo-boxes have been selected.
        BooleanBinding cond1 = Bindings.isNull(q2box.valueProperty());
        BooleanBinding cond2 = Bindings.isNull(q8box.valueProperty());
        BooleanBinding cond3 = Bindings.isNull(q9box.valueProperty());
        BooleanBinding cond4 = Bindings.isNull(q10box.valueProperty());
        BooleanBinding cond5 = Bindings.isNull(q11box.valueProperty());
        BooleanBinding booleanBind = Bindings.or(cond1,cond2).or(cond3).or(cond4).or(cond5);
        submitButton.disableProperty().bind(booleanBind);

        grid.add(submitButton, 0, 13, 2, 1);
        primaryStage.show();
    }
}